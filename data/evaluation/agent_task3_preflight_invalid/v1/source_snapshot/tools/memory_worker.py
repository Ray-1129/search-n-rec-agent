"""Run with python -m tools.memory_worker; no transcript/secret logging."""
import argparse
import json
import logging
import signal
import threading
from time import time
from uuid import uuid4

from agent.accounts import CURRENT_USER, get_store
from agent.dynamic_memory import MemoryStore, extract, memory_encoder, preference_text


class Worker:
    def __init__(self, accounts=None, extractor=None, encoder_factory=None):
        self.store = MemoryStore(accounts or get_store())
        self.extractor = extractor or extract
        self.encoder_factory = encoder_factory or memory_encoder
        self.owner = uuid4().hex

    def once(self):
        job = self.store.claim(self.owner)
        if not job:
            return False
        stop = threading.Event()
        def heartbeat():
            while not stop.wait(30):
                if not self.store.renew(job):
                    return
        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        binding = CURRENT_USER.set(job['user_id'])
        try:
            if job['kind'] == 'extract':
                result = self.extractor(self.store.message(job))
                self.store.apply(job, result)
            else:
                item = self.store.get_preference(job['user_id'], job['entity_id'])
                if item['version'] != job['version'] or item['status'] != 'active' or (item['expires'] is not None and item['expires'] <= time()):
                    # Commit cancellation without spending model resources.
                    with self.store.accounts.connect() as db:
                        db.execute("UPDATE memory_jobs SET status='cancelled' WHERE id=? AND owner=?", (job['id'],self.owner))
                else:
                    item['value'] = json.loads(item['value'])
                    text = preference_text(item)
                    encoder = self.encoder_factory()
                    vector = encoder.encode_documents([text], batch_size=1)[0]
                    from retrieval.vector_search import MODEL_ID, MODEL_REVISION
                    self.store.save_vector(job,vector,MODEL_ID,MODEL_REVISION,text)
        except Exception as exc:
            self.store.fail(job,exc)
            logging.warning('memory job %s failed: %s',job['id'],type(exc).__name__)
        finally:
            CURRENT_USER.reset(binding)
            stop.set(); thread.join(timeout=1)
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Process at most one ready job and exit')
    parser.add_argument('--poll-seconds', type=float, default=2)
    args = parser.parse_args()
    if args.poll_seconds <= 0:
        parser.error('poll-seconds must be positive')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    worker = Worker()
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_:stop.set())
    signal.signal(signal.SIGTERM, lambda *_:stop.set())
    last_cleanup = 0
    while not stop.is_set():
        if time() - last_cleanup >= 86400:
            worker.store.expire(); last_cleanup=time()
        processed = worker.once()
        if args.once:
            return
        if not processed:
            stop.wait(args.poll_seconds)


if __name__ == '__main__':
    main()
