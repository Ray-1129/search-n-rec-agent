"""Durable shopping conversations, separate from transient search clarification."""
import json
from time import time
from uuid import uuid4
from fastapi import HTTPException

TTL_SECONDS = 1800
MAX_TURNS = 20


class ChatStore:
    def __init__(self, accounts):
        self.accounts = accounts
        with accounts.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS shopping_chats (
                chat_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                updated REAL NOT NULL, payload TEXT NOT NULL)''')

    def create(self, user_id, config):
        value = dict(chat_id=uuid4().hex, user_id=user_id, updated=time(),
                     config=config, turns=0, query='', results=[], messages=[],
                     reason='', clarifications=0, session_id=None, task_id=None,
                     selected_product=None)
        with self.accounts.connect() as db:
            db.execute('INSERT INTO shopping_chats VALUES (?,?,?,?)',
                       (value['chat_id'], user_id, value['updated'], json.dumps(value)))
        return value

    def get(self, chat_id, user_id):
        with self.accounts.connect() as db:
            row = db.execute('SELECT * FROM shopping_chats WHERE chat_id=? AND user_id=?',
                             (chat_id, user_id)).fetchone()
        if row is None:
            raise HTTPException(404, '对话不存在。')
        if time() - row['updated'] >= TTL_SECONDS:
            raise HTTPException(410, '对话已过期，请开始新对话。')
        value = json.loads(row['payload'])
        if value['turns'] >= MAX_TURNS:
            raise HTTPException(409, '已达到20轮上限，请开始新对话。')
        return value

    def save(self, value):
        value['updated'] = time()
        with self.accounts.connect() as db:
            db.execute('UPDATE shopping_chats SET updated=?, payload=? WHERE chat_id=? AND user_id=?',
                       (value['updated'], json.dumps(value, ensure_ascii=False),
                        value['chat_id'], value['user_id']))
