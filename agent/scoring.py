"""Risk score and $605M allocation, same math as the Relance contract.

score = 100 * sum(weight * normalized), after weights are scaled to sum to 1.
normalized is 0–1 and higher means more risk.

Allocation funds whole projects in score order (highest first). A project is
skipped when the remaining budget does not cover its full cost. A later,
cheaper project can still be funded. cut_line_rank is the risk rank of the
last project that received money.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

DEFAULT_WEIGHTS = {
    "building_condition": 0.22,
    "system_condition": 0.18,
    "energy_use": 0.14,
    "building_age": 0.12,
    "fci": 0.14,
    "educational_suitability": 0.12,
    "enrollment_pressure": 0.08,
}

ALLOCATION_METHOD = (
    "greedy_whole_project_by_risk_desc: "
    "score = 100 * sum(weight * normalized) after weights are scaled to sum to 1; "
    "sort by score descending, then project_id ascending; "
    "fund cost.total_usd (or capital_plan_usd when total is missing or zero) "
    "while the remaining budget covers the whole project; "
    "do not fund a fraction of a project; a later cheaper project may still fit. "
    "cut_line_rank is the risk rank of the last funded project. "
    "This sensitivity does not edit the allocation file."
)


def as_int_usd(value) -> int:
    if value is None or value == "":
        return 0
    try:
        return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        return 0


def project_cost_usd(project: dict) -> int:
    cost = project.get("cost") or {}
    total = as_int_usd(cost.get("total_usd"))
    if total > 0:
        return total
    return as_int_usd(cost.get("capital_plan_usd"))


def weights_for_scoring(weights: dict) -> dict[str, float]:
    clean: dict[str, float] = {}
    for key, value in (weights or {}).items():
        number = float(value)
        if number < 0:
            raise ValueError(f"Weight for {key} is negative.")
        clean[str(key)] = number
    total = sum(clean.values())
    if total <= 0:
        raise ValueError("Weights must sum to a positive number.")
    if abs(total - 1.0) <= 1e-9:
        return clean
    return {key: value / total for key, value in clean.items()}


def normalize_weights(weights: dict) -> dict[str, float]:
    clean = {}
    for key, value in (weights or {}).items():
        number = float(value)
        if number < 0:
            raise ValueError(f"Weight for {key} is negative.")
        clean[str(key)] = number
    total = sum(clean.values())
    if total <= 0:
        raise ValueError("Weights must sum to a positive number.")
    return {key: value / total for key, value in clean.items()}


def formula_score(project: dict, weights: dict) -> float:
    factors: dict[str, float] = {}
    for factor in (project.get("risk") or {}).get("factors") or []:
        key = str(factor.get("key") or "")
        if not key:
            continue
        try:
            factors[key] = float(factor.get("normalized") or 0)
        except (TypeError, ValueError):
            factors[key] = 0.0
    total = 0.0
    for key, weight in weights.items():
        total += float(weight) * factors.get(str(key), 0.0)
    return 100.0 * total


def tier_for(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 55:
        return "high"
    if score >= 35:
        return "medium"
    return "low"


def missing_factor_keys(project: dict, weights: dict) -> list[str]:
    present = {
        str(factor.get("key"))
        for factor in (project.get("risk") or {}).get("factors") or []
        if factor.get("key")
    }
    return [key for key in weights if key not in present]


def allocate(projects: list[dict], weights: dict, budget_usd: int) -> dict:
    """Recompute scores and fund whole projects until the budget is exhausted."""
    scaled = weights_for_scoring(weights)
    budget = as_int_usd(budget_usd)
    decorated = []
    for project in projects:
        score = formula_score(project, scaled)
        project_id = str(project.get("project_id") or "")
        decorated.append((score, project_id, project))
    decorated.sort(key=lambda item: (-item[0], item[1]))
    remaining = budget
    funded = []
    deferred = []
    cumulative = 0
    for rank, (score, project_id, project) in enumerate(decorated, start=1):
        cost = project_cost_usd(project)
        row_score = round(score, 4)
        if cost <= remaining:
            remaining -= cost
            cumulative += cost
            funded.append(
                {
                    "project_id": project_id,
                    "amount_usd": cost,
                    "cumulative_usd": cumulative,
                    "rank": rank,
                    "score": row_score,
                }
            )
        else:
            deferred.append(
                {
                    "project_id": project_id,
                    "amount_usd": cost,
                    "rank": rank,
                    "score": row_score,
                    "reason": (
                        f"Below the cut line. Remaining budget ${remaining:,} does not cover "
                        f"the project cost ${cost:,}."
                    ),
                }
            )
    return {
        "budget_total_usd": budget,
        "method": ALLOCATION_METHOD,
        "funded": funded,
        "deferred": deferred,
        "cut_line_rank": funded[-1]["rank"] if funded else 0,
        "unallocated_usd": remaining,
        "weights": scaled,
    }
