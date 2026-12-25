"""A large catalogue must not hold up the event loop while the app starts (#346)."""

import threading

from core_contracts import object_storage
from core_contracts.extensions.catalog import managed_catalog


async def test_stored_heads_are_checked_beside_the_loop(runtime, monkeypatch):
    seen = []
    monkeypatch.setattr(
        managed_catalog, "validate_heads", lambda *_: seen.append(threading.get_ident())
    )
    await managed_catalog.restore_heads(runtime, runtime.state, None)
    assert seen and seen[0] != threading.get_ident()


async def test_entries_are_decoded_one_by_one(monkeypatch):
    """One document of all entries would block every thread while it is read."""
    sizes, threads = [], set()
    original = object_storage.json.loads

    def loads(text):
        sizes.append(len(text))
        threads.add(threading.get_ident())
        return original(text)

    class Connection:
        async def fetch(self, _):
            head = {"key": "a", "payload": '{"revision":3}'}
            rows = [{**head, "entry": f"e{n}", "content": f'{{"n":{n}}}'} for n in range(500)]
            return [*rows, {"key": "b", "payload": "{}", "entry": None, "content": None}]

    monkeypatch.setattr(object_storage.json, "loads", loads)
    result = await object_storage.load_catalog_snapshot(Connection())
    assert result["b"] == {"entries": {}}
    assert result["a"]["revision"] == 3 and result["a"]["entries"]["e499"] == {"n": 499}
    assert max(sizes) < 20 and threading.get_ident() not in threads
