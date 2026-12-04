"""Suite-wide pytest hooks.

CI sharding. The validate job runs the suite as several parallel jobs; each sets
PYTEST_SHARDS (how many jobs) and PYTEST_SHARD (which one, from 0) and keeps
every PYTEST_SHARDS-th test of the collected order, starting at PYTEST_SHARD.
Every test lands in exactly one shard, and adjacent tests (the parametrisations
of one slow replay, say) are spread across shards rather than piled on one.

Unset, or PYTEST_SHARDS=1, runs everything: a local `pytest tests/` is
unaffected. Collection order is deterministic (pytest-xdist already relies on
that), so every xdist worker inside a shard selects the same tests.
"""

import os


def pytest_collection_modifyitems(config, items):
    shards = int(os.environ.get("PYTEST_SHARDS", "1"))
    if shards <= 1:
        return
    shard = int(os.environ["PYTEST_SHARD"])
    if not 0 <= shard < shards:
        raise ValueError(f"PYTEST_SHARD={shard} is outside 0..{shards - 1}")
    keep = [item for i, item in enumerate(items) if i % shards == shard]
    drop = [item for i, item in enumerate(items) if i % shards != shard]
    config.hook.pytest_deselected(items=drop)
    items[:] = keep
