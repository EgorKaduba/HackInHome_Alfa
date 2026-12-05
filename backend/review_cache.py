"""Bounded in-process cache. Concurrent callers share the same in-flight review."""
from collections import OrderedDict
from concurrent.futures import Future
from threading import Lock


class ReviewCache:
    def __init__(self, capacity=128):
        self.capacity = capacity
        self.entries = OrderedDict()
        self.pending = {}
        self.lock = Lock()

    def resolve(self, key, compute, timeout=None):
        with self.lock:
            if key in self.entries:
                self.entries.move_to_end(key)
                return self.entries[key], "hit"
            owner = key not in self.pending
            if owner:
                self.pending[key] = Future()
            future = self.pending[key]
        if not owner:
            return future.result(timeout=timeout), "shared"
        try:
            value = compute()
        except BaseException as exc:
            with self.lock:
                self.pending.pop(key)
                future.set_exception(exc)
            raise
        with self.lock:
            self.entries[key] = value
            if len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
            self.pending.pop(key)
            future.set_result(value)
        return value, "miss"
