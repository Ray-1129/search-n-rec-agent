"""Request-scoped inclusive stage timings; no query, identity, or credentials."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
import logging
from time import perf_counter
from uuid import uuid4

CURRENT = ContextVar('performance_trace', default=None)
LOGGER = logging.getLogger('uvicorn.error.search_performance')


@contextmanager
def span(name):
    trace = CURRENT.get()
    if trace is None:
        yield
        return
    started = perf_counter()
    failed = False
    try:
        yield
    except BaseException:
        failed = True
        raise
    finally:
        row = trace.setdefault('stages', {}).setdefault(name, dict(ms=0., calls=0, errors=0))
        row['ms'] += (perf_counter() - started) * 1000
        row['calls'] += 1
        row['errors'] += int(failed)


def measured(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with span(name):
                return fn(*args, **kwargs)
        return wrapped
    return decorate


@contextmanager
def trace_request(name, *, emit=True):
    trace = dict(event='search_performance', trace_id=uuid4().hex, operation=name,
                 timings='inclusive; nested stages must not be added together')
    token = CURRENT.set(trace)
    started = perf_counter()
    try:
        yield trace
    finally:
        trace['total_ms'] = (perf_counter() - started) * 1000
        CURRENT.reset(token)
        if emit:
            LOGGER.info(json.dumps(trace, ensure_ascii=False))


@contextmanager
def timed_lock(lock):
    with span('agent.queue_wait'):
        lock.acquire()
    try:
        yield
    finally:
        lock.release()
