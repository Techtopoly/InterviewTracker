"""Cost accounting: per-model rates, batch discount, cache multipliers."""

from pricing import BATCH_DISCOUNT, compute_cost, price_for


def test_price_for_known_and_unknown_models():
    assert price_for("claude-haiku-4-5-20251001") == (1.0, 5.0)
    # Unknown model falls back to the (safe, high) default so cost isn't undercounted.
    assert price_for("mystery-model") == (15.0, 75.0)


def test_compute_cost_basic():
    # 1M input + 1M output on Opus = $15 + $75.
    assert compute_cost("claude-opus-4-8", 1_000_000, 1_000_000) == 90.0


def test_batch_halves_cost():
    full = compute_cost("claude-opus-4-8", 1_000_000, 1_000_000)
    batched = compute_cost("claude-opus-4-8", 1_000_000, 1_000_000, batch=True)
    assert batched == round(full * BATCH_DISCOUNT, 6) == 45.0


def test_cache_read_is_cheaper_than_fresh_input():
    fresh = compute_cost("claude-haiku-4-5-20251001", input_tokens=1_000_000)
    cached = compute_cost("claude-haiku-4-5-20251001", cache_read_tokens=1_000_000)
    assert cached < fresh
    assert cached == 0.1  # 1.0/Mtok * 0.1 read multiplier
