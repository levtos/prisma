from core_contracts.extension_documents import described

from .test_blueprint import SOURCE


def test_a_large_inventory_is_read_once_and_then_answered_from_memory():
    # Found by the load probe: with more versions than cache places, every list read them all.
    sources = [SOURCE.replace("id: day_cycle_24", f"id: stored_{n}") for n in range(600)]
    described.cache_clear()
    first = [described(source) for source in sources]
    assert [described(source) for source in sources] == first
    assert described.cache_info().hits == len(sources)
