"""Model pricing + cost accounting.

Prices are USD per **million** tokens and this module is the single place to
adjust them when Anthropic pricing changes. Costs are derived locally from the
`usage` block every Messages/Batches response returns, so the app can track
spend against a user-set budget without any billing API.

The Message Batches API bills at 50% of the synchronous rate (``BATCH_DISCOUNT``).
Prompt caching reads are billed at ~0.1x the input rate and cache writes at
~1.25x (``CACHE_READ_MULT`` / ``CACHE_WRITE_MULT``).
"""

BATCH_DISCOUNT = 0.5
CACHE_READ_MULT = 0.1
CACHE_WRITE_MULT = 1.25

# model -> (input_per_mtok, output_per_mtok) in USD.
PRICING: dict[str, tuple[float, float]] = {
    "claude-opus-4-8": (15.0, 75.0),
    "claude-sonnet-5": (3.0, 15.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
}
DEFAULT_PRICE = (15.0, 75.0)


def price_for(model: str) -> tuple[float, float]:
    return PRICING.get(model, DEFAULT_PRICE)


def compute_cost(
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    *,
    batch: bool = False,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Return the USD cost of a single call, rounded to 6 decimals."""
    in_rate, out_rate = price_for(model)
    cost = (
        input_tokens * in_rate
        + output_tokens * out_rate
        + cache_read_tokens * in_rate * CACHE_READ_MULT
        + cache_write_tokens * in_rate * CACHE_WRITE_MULT
    ) / 1_000_000
    if batch:
        cost *= BATCH_DISCOUNT
    return round(cost, 6)
