"""Cost guard: estimate before any large LLM run and refuse to exceed the cap.

Rule from the README: before any run with more than 50 LLM calls, print the estimated
cost and enforce a cap.
"""

from __future__ import annotations

from dataclasses import dataclass


class CostCapExceeded(RuntimeError):
    pass


class MissingPrice(ValueError):
    pass


@dataclass(frozen=True)
class CallEstimate:
    """Expected usage for one kind of call, e.g. 'chat' or 'judge'."""

    kind: str  # key prefix in prices: chat | judge | embedding
    n_calls: int
    input_tokens_per_call: int
    output_tokens_per_call: int = 0


def estimate_gbp(calls: list[CallEstimate], prices_gbp_per_million: dict[str, float | None]) -> float:
    total = 0.0
    for c in calls:
        if c.kind == "embedding":
            keys = {"embedding": c.input_tokens_per_call}
        else:
            keys = {f"{c.kind}_input": c.input_tokens_per_call, f"{c.kind}_output": c.output_tokens_per_call}
        for key, tokens in keys.items():
            if tokens == 0:
                continue
            price = prices_gbp_per_million.get(key)
            if price is None:
                raise MissingPrice(f"No price set for '{key}' in configs/*.yaml -> cost.prices_gbp_per_million")
            total += c.n_calls * tokens * price / 1_000_000
    return total


def check_budget(
    calls: list[CallEstimate],
    prices_gbp_per_million: dict[str, float | None],
    cap_gbp: float,
    confirm_over_calls: int = 50,
) -> float:
    """Print the estimate for big runs and raise if it exceeds the cap. Returns the estimate."""
    n = sum(c.n_calls for c in calls)
    if n <= confirm_over_calls:
        return 0.0
    est = estimate_gbp(calls, prices_gbp_per_million)
    print(f"[cost] {n} LLM calls, estimated £{est:.2f} (cap £{cap_gbp:.2f})")
    if est > cap_gbp:
        raise CostCapExceeded(f"Estimated £{est:.2f} exceeds cap £{cap_gbp:.2f}")
    return est
