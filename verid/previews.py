"""Small, per-server cache of immutable preview representations.

A page request always fetches and verifies the stored JSON bytes before cache lookup.
Runs, original downloads, consistency checks and exports never consult this cache.
"""
from __future__ import annotations

from collections import OrderedDict
import json
from threading import Lock

MAX_ITEMS = 4
MAX_BYTES = 1024 * 1024
MAX_CELLS = 50000


class PreviewCache:
    def __init__(self):
        self._lock = Lock()
        self._items = OrderedDict()
        self._bytes = self._cells = 0

    def get(self, key, raw):
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key][0]
            parsed = json.loads(raw)
            cells = sum(map(len, parsed["table"]))
            size = len(raw)
            if size > MAX_BYTES or cells > MAX_CELLS:
                return parsed
            while self._items and (len(self._items) >= MAX_ITEMS or self._bytes + size > MAX_BYTES
                                   or self._cells + cells > MAX_CELLS):
                _, (_, cost, count) = self._items.popitem(last=False)
                self._bytes -= cost
                self._cells -= count
            self._bytes += size
            self._cells += cells
            self._items[key] = parsed, size, cells
            return parsed

    def clear(self):
        with self._lock:
            self._items.clear()
            self._bytes = self._cells = 0


def verified_preview(db, file, cache=None):
    key = file["objects"]["preview"]
    raw = db.get(key)
    return json.loads(raw) if cache is None else cache.get(key, raw)
