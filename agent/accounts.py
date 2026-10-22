"""Durable real accounts and user-owned data, separate from synthetic fixtures."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import os
import secrets
import sqlite3
from time import time
from uuid import uuid4
from retrieval.performance import span

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

CURRENT_USER = ContextVar('account_user', default=None)
SESSION_SECONDS = 7 * 24 * 3600
HASHER = PasswordHasher()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class AccountStore:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get('ACCOUNT_DB_PATH') or
                         Path(__file__).resolve().parents[1] / 'data/accounts/accounts.sqlite3')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY, username TEXT NOT NULL,
                    username_key TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
                    created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id),
                    csrf TEXT NOT NULL, expires REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS profiles (
                    user_id TEXT PRIMARY KEY REFERENCES accounts(id), payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id),
                    content TEXT NOT NULL, created REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS memories_owner ON memories(user_id, created);
                CREATE TABLE IF NOT EXISTS chats (
                    task_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES accounts(id),
                    payload TEXT NOT NULL, updated REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS chats_owner ON chats(user_id, updated);
                CREATE TABLE IF NOT EXISTS login_attempts (
                    bucket TEXT NOT NULL, attempted REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS attempts_bucket ON login_attempts(bucket, attempted);
            ''')
        from agent.dynamic_memory import migrate
        migrate(self)

    @contextmanager
    def connect(self):
        with span('sqlite.accounts_transaction'):
            db = sqlite3.connect(self.path, timeout=30)
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            try:
                with db:
                    yield db
            finally:
                db.close()

    def register(self, username, password):
        user = dict(id=str(uuid4()), username=username)
        encoded = HASHER.hash(password)
        with self.connect() as db:
            db.execute('INSERT INTO accounts VALUES (?,?,?,?,?)',
                       (user['id'], username, username.casefold(), encoded, time()))
        return user

    def login(self, username, password, address):
        # Reserve attempts transactionally before hashing, across threads/processes.
        buckets = [token_hash('name:' + username.casefold()), token_hash('ip:' + address)]
        now = time()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM login_attempts WHERE attempted<?', (now - 900,))
            for bucket, limit in zip(buckets, (10, 50)):
                count = db.execute('SELECT COUNT(*) FROM login_attempts WHERE bucket=?', (bucket,)).fetchone()[0]
                if count >= limit:
                    raise OverflowError('请稍后再试')
            db.executemany('INSERT INTO login_attempts VALUES (?,?)', [(b, now) for b in buckets])
            row = db.execute('SELECT * FROM accounts WHERE username_key=?', (username.casefold(),)).fetchone()
        try:
            # Use an Argon2 hash for nonexistent names too, avoiding a fast-path oracle.
            HASHER.verify(row['password_hash'] if row else dummy_hash(), password)
        except (VerificationError, InvalidHashError):
            return None
        if not row:
            return None
        with self.connect() as db:
            db.execute('DELETE FROM login_attempts WHERE bucket=?', (buckets[0],))
            if HASHER.check_needs_rehash(row['password_hash']):
                db.execute('UPDATE accounts SET password_hash=? WHERE id=?', (HASHER.hash(password), row['id']))
        return dict(id=row['id'], username=row['username'])

    def new_session(self, user_id):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE expires<=?', (time(),))
            db.execute('INSERT INTO sessions VALUES (?,?,?,?)',
                       (token_hash(token), user_id, csrf, time() + SESSION_SECONDS))
        return token, csrf

    def session(self, token):
        if not token or len(token) > 256:
            return None
        with self.connect() as db:
            row = db.execute('''SELECT accounts.id, accounts.username, sessions.csrf
                FROM sessions JOIN accounts ON accounts.id=sessions.user_id
                WHERE token_hash=? AND expires>?''', (token_hash(token), time())).fetchone()
        return dict(row) if row else None

    def logout(self, token):
        with self.connect() as db:
            db.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash(token or ''),))

    def profile(self, user_id):
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE id=?', (user_id,)).fetchone():
                raise KeyError(user_id)
            row = db.execute('SELECT payload FROM profiles WHERE user_id=?', (user_id,)).fetchone()
        return {**dict(user_id=user_id, preferred_price=None, preferred_material=[], recent_categories=[],
                       source='account', is_synthetic=False), **(json.loads(row[0]) if row else {})}

    def save_profile(self, user_id, payload):
        with self.connect() as db:
            db.execute('INSERT INTO profiles VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload',
                       (user_id, json.dumps(payload, ensure_ascii=False, allow_nan=False)))
        return self.profile(user_id)

    def memories(self, user_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                'SELECT id, content, created FROM memories WHERE user_id=? ORDER BY created DESC, id LIMIT 100', (user_id,))]

    def add_memory(self, user_id, content):
        item = dict(id=uuid4().hex, content=content, created=time())
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM memories WHERE user_id=?', (user_id,)).fetchone()[0] >= 100:
                raise OverflowError('最多保存100条长期记忆，请先删除不再需要的内容。')
            db.execute('INSERT INTO memories VALUES (?,?,?,?)', (item['id'], user_id, content, item['created']))
        return item

    def delete_memory(self, user_id, memory_id):
        with self.connect() as db:
            if not db.execute('DELETE FROM memories WHERE id=? AND user_id=?', (memory_id, user_id)).rowcount:
                raise KeyError(memory_id)

    def save_chat(self, user_id, task_id, payload):
        with self.connect() as db:
            db.execute('''INSERT INTO chats VALUES (?,?,?,?) ON CONFLICT(task_id)
                DO UPDATE SET payload=excluded.payload, updated=excluded.updated
                WHERE chats.user_id=excluded.user_id''',
                (task_id, user_id, json.dumps(payload, ensure_ascii=False), time()))

    def chats(self, user_id):
        with self.connect() as db:
            return [dict(task_id=r['task_id'], updated=r['updated'], **json.loads(r['payload'])) for r in
                    db.execute('SELECT * FROM chats WHERE user_id=? ORDER BY updated DESC LIMIT 100', (user_id,))]


@lru_cache(maxsize=1)
def dummy_hash():
    return HASHER.hash(secrets.token_urlsafe(32))


@lru_cache(maxsize=1)
def get_store():
    return AccountStore()
