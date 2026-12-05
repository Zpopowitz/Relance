"""FY27–FY31 capital sequencing.

The city capital-plan file does not publish a dollar column for each fiscal
year. This module turns publish_status into a starting year, spreads each
project's escalated cost with a documented curve, and chooses start years
(and district-program shares) so the same annual cash produces less delay.

Dollars in the solver are the escalated totals from output/cost_model.json.
Moving a project earlier or later does not change that total. The cost of
being off the published year is cost_of_delay from the same file, so
escalation is not counted twice.
"""

from __future__ import annotations

import importlib.util
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PLAN_YEARS = ["FY27", "FY28", "FY29", "FY30", "FY31"]
OVERFLOW_YEARS = ["FY32", "FY33", "FY34"]
# January of calendar year Y falls in this plan as follows:
# 2027 → FY27, 2028 → FY28, 2029 → FY29, 2030 → FY30, 2031 → FY31.
# In-construction work is already underway in FY27 (the plan year that
# contains December 2026).

# Share of escalated cost by year of the job. Sums to 1.
# Judgment, aligned with the durations in costmodel/METHOD.md
# (repair 1.5 → 2 fiscal years, renovation 3, new building 4.5 → 5,
# and a 4-year remaining curve when construction has already started).
STANDARD_CURVES = {
    "repair": [0.40, 0.60],
    "renovation": [0.20, 0.50, 0.30],
    "new": [0.10, 0.18, 0.34, 0.24, 0.14],
    "study": [0.45, 0.55],
    "other": [0.25, 0.50, 0.25],
}
IN_CONSTRUCTION_CURVES = {
    "repair": [0.70, 0.30],
    "renovation": [0.45, 0.35, 0.20],
    "new": [0.35, 0.30, 0.22, 0.13],
    "study": [0.65, 0.35],
    "other": [0.50, 0.35, 0.15],
}

# District programs that keep a floor each year so the solver cannot
# pause life safety, drinking water, or elevator access to free cash.
SAFETY_ANNUAL_IDS = {
    "CPS24969",  # radiator covers
    "CPS24979",  # drinking water
    "CPS25172",  # security cameras
    "CPS25234",  # elevators
    "CPS25314",  # security and life safety
}

PIN_STATUSES = {"In Construction", "In Design", "Implementation Underway"}
DEFAULT_RISK_RATE = 0.02
DEFAULT_SEED = 2026
# Max share of a district program in any one fiscal year.
ANNUAL_MAX_SHARE = 0.50
SAFETY_MIN_SHARE = 0.10
# One hundredth of one percent of program dollars. Keeps the solver from
# reshuffling a program when the delay dollars do not change.
EVEN_TIEBREAK = 1e-4


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def delay_at(slip: float, c1: float, c3: float, c5: float) -> float:
    """Dollar cost of starting `slip` years off the published year.

    Positive slip is late. Negative slip is early, and the sign flips, so
    starting a year early is worth the model's one-year delay cost.
    The 1-, 3-, and 5-year points are connected with straight lines.
    Past five years the 3-to-5 slope continues.
    """
    if abs(slip) < 1e-9:
        return 0.0
    sign = 1.0 if slip > 0 else -1.0
    span = abs(float(slip))
    if span <= 1.0:
        value = c1 * span
    elif span <= 3.0:
        value = c1 + (c3 - c1) * (span - 1.0) / 2.0
    elif span <= 5.0:
        value = c3 + (c5 - c3) * (span - 3.0) / 2.0
    else:
        value = c5 + (span - 5.0) * (c5 - c3) / 2.0
    return sign * value


def exposure_at(slip: float, risk_score: float, capital_usd: float, risk_rate: float) -> float:
    """Extra penalty for a late start, scaled by the risk score.

    Early starts do not get a bonus here. Their bonus is the negative delay.
    """
    if slip <= 1e-9 or capital_usd <= 0 or risk_rate <= 0:
        return 0.0
    return float(slip) * (float(risk_score) / 100.0) * float(capital_usd) * float(risk_rate)


def apportion(weights: list[float], total: int) -> list[int]:
    """Split an integer total across buckets in proportion to weights.

    The largest fractional remainders get the leftover dollars, so the
    pieces sum to `total`.
    """
    n = len(weights)
    if n == 0:
        return []
    if total <= 0:
        return [0] * n
    weight_sum = sum(weights)
    if weight_sum <= 0:
        raw = [total / n] * n
    else:
        raw = [total * (w / weight_sum) for w in weights]
    floors = [int(math.floor(x + 1e-9)) for x in raw]
    leftover = int(total) - sum(floors)
    order = sorted(range(n), key=lambda i: (raw[i] - floors[i], -i), reverse=True)
    for k in range(max(0, leftover)):
        floors[order[k % n]] += 1
    return floors


def preferred_start_index(status: str, schedule: str) -> int:
    """First fiscal-year index (0 = FY27) for a project that is not a district program."""
    if status == "In Construction":
        return 0
    if schedule == "study":
        return {
            "In Design": 0,
            "Study Underway": 0,
            "To Be Scheduled": 3,
            "New Project": 2,
        }.get(status, 2)
    if status == "In Design":
        return 1  # cost model: construction starts calendar 2028 → FY28
    if status == "Study Underway":
        return 2  # cost model: construction starts calendar 2029 → FY29
    if status == "To Be Scheduled":
        return 3
    if status == "New Project":
        return 2
    return 2


def curve_for(status: str, schedule: str) -> list[float]:
    if schedule == "annual":
        return [0.20, 0.20, 0.20, 0.20, 0.20]
    table = IN_CONSTRUCTION_CURVES if status == "In Construction" else STANDARD_CURVES
    curve = table.get(schedule) or STANDARD_CURVES["other"]
    if abs(sum(curve) - 1.0) > 1e-9:
        raise RuntimeError(f"curve for {schedule}/{status} sums to {sum(curve)}")
    return list(curve)


def lane_for(status: str, schedule: str) -> str:
    if schedule == "annual" or status == "Annual Program":
        return "district_program"
    if status == "In Construction":
        return "in_construction"
    if status == "In Design":
        return "in_design"
    return "not_yet_scheduled"


def is_pinned(status: str, schedule: str) -> tuple[bool, str]:
    if schedule == "annual" or status == "Annual Program":
        return False, ""
    if status == "In Construction":
        return True, "Already in construction. The cash starts in FY27 and cannot move."
    if status == "In Design":
        return True, "Already in design. The start year is fixed to the published schedule."
    if status == "Study Underway" and schedule == "study":
        return True, "The study is already underway, and this line is the study itself."
    if status == "Implementation Underway":
        return True, "Implementation is already underway."
    return False, ""


@dataclass
class Project:
    project_id: str
    project_name: str
    school_name: str
    building_id: str | None
    neighborhood: str | None
    publish_status: str
    schedule_class: str
    project_type: str
    lane: str
    pinned: bool
    pin_reason: str
    preferred_start: int
    curve: list[float]
    capital_usd: int
    escalated_usd: int
    net_city_usd: int
    expended_usd: int
    c1: float
    c3: float
    c5: float
    risk_score: float
    risk_rank: int
    risk_tier: str
    safety_annual: bool
    msba_in_pipeline: bool
    annual: bool = False

    def duration(self) -> int:
        return len(self.curve)

    def feasible_starts(self, n_years: int) -> list[int]:
        if self.annual:
            return []
        if self.pinned:
            start = self.preferred_start
            if start < 0:
                start = 0
            if start + self.duration() > n_years:
                start = max(0, n_years - self.duration())
            return [start]
        last = n_years - self.duration()
        if last < 0:
            return [0]
        return list(range(last + 1))


@dataclass
class Decision:
    """Either a start year index or a share of escalated cost per year."""

    kind: str  # "start" or "shares"
    start: int = 0
    shares: list[float] = field(default_factory=list)

    def as_dict(self) -> dict:
        if self.kind == "start":
            return {"kind": "start", "start": self.start}
        return {"kind": "shares", "shares": [round(s, 6) for s in self.shares]}


def _load_schedule_classes() -> dict[str, str]:
    path = ROOT / "costmodel" / "run.py"
    if not path.exists():
        return {}
    spec = importlib.util.spec_from_file_location("relance_costmodel_schedules", path)
    if spec is None or spec.loader is None:
        return {}
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    meta = getattr(module, "PROJECT_META", {})
    return {pid: (row.get("schedule") or "other") for pid, row in meta.items()}


def load_catalog(root: Path | None = None) -> tuple[list[Project], list[str]]:
    root = root or ROOT
    problems: list[str] = []
    projects_path = root / "output" / "projects.json"
    cost_path = root / "output" / "cost_model.json"
    if not projects_path.exists() or not cost_path.exists():
        raise SystemExit(
            "Need output/projects.json and output/cost_model.json. "
            "Those files are produced by analysis/run.py and costmodel/run.py."
        )
    projects_doc = json.loads(projects_path.read_text())
    cost_doc = json.loads(cost_path.read_text())
    by_risk = {p["project_id"]: p for p in projects_doc["projects"]}
    schedules = _load_schedule_classes()
    catalog: list[Project] = []
    for row in cost_doc["projects"]:
        pid = row["project_id"]
        risk_row = by_risk.get(pid)
        if risk_row is None:
            problems.append(f"{pid} is in the cost model and missing from output/projects.json.")
            risk_score, risk_rank, risk_tier = 0.0, 99, "low"
            school = row.get("school_name") or ""
            building = row.get("building_id")
            neighborhood = row.get("neighborhood")
            project_type = row.get("project_type") or "other"
        else:
            risk = risk_row["risk"]
            risk_score = float(risk["score"])
            risk_rank = int(risk["rank"])
            risk_tier = str(risk["tier"])
            school = risk_row.get("school_name") or row.get("school_name") or ""
            building = risk_row.get("building_id")
            neighborhood = risk_row.get("neighborhood")
            project_type = risk_row.get("project_type") or row.get("project_type") or "other"
        status = (row.get("publish_status") or "").strip()
        schedule = schedules.get(pid)
        if schedule is None:
            problems.append(
                f"{pid} has no schedule class in costmodel/run.py. "
                "It was treated as a two-year repair."
            )
            schedule = "repair"
        if status == "Annual Program":
            schedule = "annual"
        pinned, reason = is_pinned(status, schedule)
        annual = schedule == "annual"
        catalog.append(
            Project(
                project_id=pid,
                project_name=row.get("project_name") or pid,
                school_name=school,
                building_id=building,
                neighborhood=neighborhood,
                publish_status=status,
                schedule_class=schedule,
                project_type=project_type,
                lane=lane_for(status, schedule),
                pinned=pinned,
                pin_reason=reason,
                preferred_start=0 if annual else preferred_start_index(status, schedule),
                curve=curve_for(status, schedule),
                capital_usd=int(row["capital_plan_usd"]),
                escalated_usd=int(row["escalated_usd"]),
                net_city_usd=int(row["net_city_cost_usd"]),
                expended_usd=int(row.get("expended_usd") or 0),
                c1=float(row["cost_of_delay_usd"]["1yr"]),
                c3=float(row["cost_of_delay_usd"]["3yr"]),
                c5=float(row["cost_of_delay_usd"]["5yr"]),
                risk_score=risk_score,
                risk_rank=risk_rank,
                risk_tier=risk_tier,
                safety_annual=pid in SAFETY_ANNUAL_IDS and annual,
                msba_in_pipeline=bool(row.get("msba_in_pipeline")),
                annual=annual,
            )
        )
    catalog.sort(key=lambda p: (p.risk_rank, p.project_id))
    if len(catalog) != 39:
        problems.append(f"Expected 39 projects, found {len(catalog)}.")
    return catalog, problems


def profile_for_start(project: Project, start: int, n_years: int) -> list[int]:
    weights = [0.0] * n_years
    for offset, share in enumerate(project.curve):
        year = start + offset
        if 0 <= year < n_years:
            weights[year] += share
    return apportion(weights, project.escalated_usd)


def even_shares(n_years: int) -> list[float]:
    return [1.0 / n_years] * n_years


def shares_to_dollars(total: int, shares: list[float]) -> list[int]:
    return apportion(list(shares), total)


def published_decision(project: Project, n_years: int) -> Decision:
    if project.annual:
        # Published district programs are split evenly across the five plan years.
        # Overflow years, when the horizon is longer, get nothing in the published case.
        shares = [0.0] * n_years
        for i, share in enumerate(even_shares(len(PLAN_YEARS))):
            if i < n_years:
                shares[i] = share
        return Decision("shares", shares=shares)
    return Decision("start", start=project.preferred_start)


def spend_vector(project: Project, decision: Decision, n_years: int) -> list[int]:
    if decision.kind == "shares":
        shares = list(decision.shares[:n_years])
        if len(shares) < n_years:
            shares.extend([0.0] * (n_years - len(shares)))
        return shares_to_dollars(project.escalated_usd, shares)
    return profile_for_start(project, decision.start, n_years)


def slip_years(project: Project, decision: Decision, n_years: int) -> float:
    if decision.kind == "shares":
        shares = decision.shares[:n_years]
        mass = sum(shares) or 1.0
        midpoint = sum(i * s for i, s in enumerate(shares)) / mass
        # The published program is centered on FY29, index 2, even when the
        # horizon grows. That is the five-year window's middle.
        return midpoint - 2.0
    return float(decision.start - project.preferred_start)


def project_costs(project: Project, decision: Decision, n_years: int, risk_rate: float) -> dict:
    slip = slip_years(project, decision, n_years)
    if project.annual:
        # A program's delay is the one-year figure times the shift of its
        # dollar-weighted middle. The 3- and 5-year points are for whole projects.
        delay = slip * project.c1
    else:
        delay = delay_at(slip, project.c1, project.c3, project.c5)
    exposure = exposure_at(slip, project.risk_score, project.capital_usd, risk_rate)
    return {
        "slip_years": slip,
        "delay_cost_usd": delay,
        "risk_exposure_usd": exposure,
        "objective_usd": delay + exposure,
    }


def column_sums(catalog: list[Project], decisions: dict[str, Decision], n_years: int) -> list[int]:
    totals = [0] * n_years
    for project in catalog:
        vector = spend_vector(project, decisions[project.project_id], n_years)
        for i, dollars in enumerate(vector):
            totals[i] += dollars
    return totals


def pinned_spend(catalog: list[Project], n_years: int) -> list[int]:
    totals = [0] * n_years
    for project in catalog:
        if not project.pinned:
            continue
        vector = profile_for_start(project, project.preferred_start, n_years)
        for i, dollars in enumerate(vector):
            totals[i] += dollars
    return totals


def published_limits(catalog: list[Project]) -> dict[str, int]:
    n = len(PLAN_YEARS)
    decisions = {p.project_id: published_decision(p, n) for p in catalog}
    totals = column_sums(catalog, decisions, n)
    return {year: totals[i] for i, year in enumerate(PLAN_YEARS)}


def even_limits(catalog: list[Project]) -> dict[str, int]:
    total = sum(p.escalated_usd for p in catalog)
    pieces = apportion([1.0] * len(PLAN_YEARS), total)
    return {year: pieces[i] for i, year in enumerate(PLAN_YEARS)}


def cut_limits(base: dict[str, int], pinned: list[int], cut: float) -> tuple[dict[str, int], str]:
    """Shrink the flexible part of the plan so the five-year total falls by `cut`.

    Projects already in design or construction stay fully funded. The cut
    comes out of everything else. If those commitments already exceed the
    reduced total, the limit is the commitment and the note says the 10
    percent cut could not be fully taken.
    """
    order = list(PLAN_YEARS)
    base_vals = [int(base[y]) for y in order]
    total = sum(base_vals)
    target = int(round(total * (1.0 - cut)))
    pinned_total = sum(pinned)
    if pinned_total >= target:
        limits = {order[i]: int(pinned[i]) for i in range(len(order))}
        note = (
            f"A {cut:.0%} cut of the five-year total would be ${target:,.0f}. "
            f"Work already in design or construction is ${pinned_total:,.0f}, "
            "which is more than that, so the cut stops at those commitments."
        )
        return limits, note
    flexible = [max(0, base_vals[i] - pinned[i]) for i in range(len(order))]
    flex_target = target - pinned_total
    scaled = apportion(flexible, flex_target)
    limits = {order[i]: int(pinned[i]) + scaled[i] for i in range(len(order))}
    note = (
        f"The five-year cash total falls by {cut:.0%}, from ${total:,.0f} to ${target:,.0f}. "
        "Projects already in design or construction keep their published cash. "
        "The reduction comes out of district programs and projects that have not started, "
        "in proportion to the room those years had."
    )
    return limits, note


def _limits_list(limits: dict[str, int], n_years: int) -> list[float]:
    vals = [float(limits.get(year, 0)) for year in PLAN_YEARS]
    if n_years > len(PLAN_YEARS):
        # Years past FY31 are outside this appropriation. No cap, expressed
        # as a ceiling well above the whole plan so overflow is a slip, not a
        # second budget.
        ceiling = sum(vals) + 1.0
        vals.extend([ceiling] * (n_years - len(PLAN_YEARS)))
    return vals


def _try_solvers(problem, seed: int):
    import pulp

    attempts = []
    solvers = [
        (
            "cbc",
            pulp.COIN_CMD(
                msg=False,
                threads=1,
                timeLimit=60,
                options=["randomCbcSeed", str(seed), "randomSeed", str(seed)],
            ),
        )
    ]
    if pulp.HiGHS(msg=False).available():
        solvers.append(("highs", pulp.HiGHS(msg=False, threads=1, timeLimit=60, random_seed=int(seed))))
    for name, solver in solvers:
        try:
            stats = problem.solve(solver)
        except Exception as exc:  # solver missing or rejected the model
            attempts.append(f"{name} failed: {exc}")
            continue
        status = getattr(stats, "status_str", "")
        if getattr(stats, "has_solution", False) and status == "Optimal":
            return name, stats, attempts
        attempts.append(f"{name} status {status or stats}")
    return None, None, attempts


def solve_milp(
    catalog: list[Project],
    limits: dict[str, int],
    mode: str,
    risk_rate: float,
    seed: int,
    allow_overflow: bool,
) -> tuple[dict[str, Decision] | None, str]:
    """Minimize delay (or risk-weighted start) inside the annual cash limits.

    `mode` is "delay" or "risk". Returns (decisions, solver_name) or (None, note).
    """
    import pulp

    n_years = len(PLAN_YEARS) + (len(OVERFLOW_YEARS) if allow_overflow else 0)
    year_caps = _limits_list(limits, n_years)
    problem = pulp.LpProblem(f"seq_{mode}", pulp.LpMinimize)
    start_vars: dict[tuple[str, int], object] = {}
    share_vars: dict[tuple[str, int], object] = {}
    objective_terms = []

    for project in catalog:
        if project.annual:
            floor = SAFETY_MIN_SHARE if project.safety_annual and not allow_overflow else 0.0
            if project.safety_annual and allow_overflow:
                floor = 0.05
            for y in range(n_years):
                low = floor if y < len(PLAN_YEARS) else 0.0
                high = ANNUAL_MAX_SHARE
                if project.safety_annual and y < len(PLAN_YEARS):
                    high = max(high, low)
                var = problem.add_variable(
                    f"a_{project.project_id}_{y}",
                    lowBound=low,
                    upBound=high,
                    cat="Continuous",
                )
                share_vars[(project.project_id, y)] = var
            problem += pulp.lpSum(share_vars[(project.project_id, y)] for y in range(n_years)) == 1
            if mode == "delay":
                # c1 * (midpoint - 2). The constant -2*c1 does not change the choice.
                for y in range(n_years):
                    var = share_vars[(project.project_id, y)]
                    objective_terms.append(var * (project.c1 * y))
                    objective_terms.append(var * (-project.c1 * 2.0))
                slip_pos = problem.add_variable(f"sp_{project.project_id}", lowBound=0)
                midpoint = pulp.lpSum(y * share_vars[(project.project_id, y)] for y in range(n_years))
                problem += slip_pos >= midpoint - 2.0
                coeff = (project.risk_score / 100.0) * project.capital_usd * risk_rate
                objective_terms.append(slip_pos * coeff)
                # Prefer the even split when the dollars are the same.
                for y in range(len(PLAN_YEARS)):
                    dev = problem.add_variable(f"dv_{project.project_id}_{y}", lowBound=0)
                    var = share_vars[(project.project_id, y)]
                    problem += dev >= var - 0.20
                    problem += dev >= 0.20 - var
                    objective_terms.append(dev * project.escalated_usd * EVEN_TIEBREAK)
            else:
                # Weight each dollar, not each share. Otherwise a small program
                # jumps the queue, because one dollar is a bigger share of it.
                for y in range(n_years):
                    weight = project.risk_score + (100 - min(project.risk_rank, 100)) * 1e-3
                    objective_terms.append(
                        share_vars[(project.project_id, y)] * (project.escalated_usd * weight * y)
                    )
            continue

        starts = project.feasible_starts(n_years)
        for start in starts:
            var = problem.add_variable(f"s_{project.project_id}_{start}", cat="Binary")
            start_vars[(project.project_id, start)] = var
            slip = float(start - project.preferred_start)
            if mode == "delay":
                cost = delay_at(slip, project.c1, project.c3, project.c5)
                cost += exposure_at(slip, project.risk_score, project.capital_usd, risk_rate)
                cost += float(start)  # $1 per year, tie-break toward earlier
                objective_terms.append(var * cost)
            else:
                weight = project.risk_score + (100 - min(project.risk_rank, 100)) * 1e-3
                objective_terms.append(var * (weight * start))
        chosen = [start_vars[(project.project_id, s)] for s in starts]
        if chosen:
            problem += pulp.lpSum(chosen) == 1

    for y in range(len(PLAN_YEARS)):
        terms = []
        for project in catalog:
            if project.annual:
                terms.append(share_vars[(project.project_id, y)] * project.escalated_usd)
            else:
                for start in project.feasible_starts(n_years):
                    profile = profile_for_start(project, start, n_years)
                    if profile[y]:
                        terms.append(start_vars[(project.project_id, start)] * profile[y])
        if terms:
            # A few dollars of slack covers rounding between a program's
            # even fifths and the integer year limit. It is not room for a project.
            problem += pulp.lpSum(terms) <= year_caps[y] + 25.0

    if not objective_terms:
        return None, "nothing to decide"
    problem += pulp.lpSum(objective_terms)
    name, _stats, attempts = _try_solvers(problem, seed)
    if name is None:
        return None, "; ".join(attempts) or "no solver"

    import pulp as pulp_mod

    decisions: dict[str, Decision] = {}
    for project in catalog:
        if project.annual:
            shares = []
            for y in range(n_years):
                raw = pulp_mod.value(share_vars[(project.project_id, y)])
                shares.append(0.0 if raw is None else float(raw))
            scale = sum(shares)
            if scale <= 0:
                return None, f"{name} returned an empty program for {project.project_id}"
            shares = [s / scale for s in shares]
            decisions[project.project_id] = Decision("shares", shares=shares)
        else:
            chosen_start = None
            best_val = -1.0
            for start in project.feasible_starts(n_years):
                raw = pulp_mod.value(start_vars[(project.project_id, start)])
                val = 0.0 if raw is None else float(raw)
                if val > best_val:
                    best_val = val
                    chosen_start = start
            if chosen_start is None or best_val < 0.5:
                return None, f"{name} did not choose a start year for {project.project_id}"
            decisions[project.project_id] = Decision("start", start=int(chosen_start))
    return decisions, name


def _pattern_menu(project: Project, n_years: int, allow_overflow: bool) -> list[list[float]]:
    """A short menu used only if the MILP solver is unavailable."""
    base = [
        [0.20, 0.20, 0.20, 0.20, 0.20],
        [0.40, 0.30, 0.20, 0.10, 0.00],
        [0.00, 0.10, 0.20, 0.30, 0.40],
        [0.45, 0.35, 0.15, 0.05, 0.00],
        [0.00, 0.05, 0.15, 0.35, 0.45],
        [0.05, 0.05, 0.30, 0.40, 0.20],
        [0.00, 0.00, 0.40, 0.40, 0.20],
        [0.35, 0.35, 0.20, 0.10, 0.00],
        [0.10, 0.15, 0.20, 0.25, 0.30],
        [0.30, 0.25, 0.20, 0.15, 0.10],
        [0.15, 0.15, 0.30, 0.25, 0.15],
    ]
    if allow_overflow:
        base.append([0.10, 0.10, 0.10, 0.10, 0.10, 0.25, 0.25, 0.00])
        base.append([0.05, 0.05, 0.10, 0.10, 0.10, 0.30, 0.20, 0.10])
        base.append([0.00, 0.00, 0.10, 0.15, 0.15, 0.20, 0.20, 0.20])
    menu = []
    floor = SAFETY_MIN_SHARE if project.safety_annual and not allow_overflow else 0.0
    if project.safety_annual and allow_overflow:
        floor = 0.05
    for pattern in base:
        shares = [0.0] * n_years
        for i, share in enumerate(pattern):
            if i < n_years:
                shares[i] = share
        if abs(sum(shares) - 1.0) > 1e-6:
            continue
        if any(s > ANNUAL_MAX_SHARE + 1e-9 for s in shares):
            continue
        if any(shares[y] + 1e-9 < floor for y in range(len(PLAN_YEARS))):
            continue
        menu.append(shares)
    if not menu:
        shares = [0.0] * n_years
        for i, share in enumerate(even_shares(len(PLAN_YEARS))):
            shares[i] = share
        menu.append(shares)
    return menu


def local_search(
    catalog: list[Project],
    limits: dict[str, int],
    mode: str,
    risk_rate: float,
    allow_overflow: bool,
) -> dict[str, Decision]:
    """Greedy improvements and pair swaps, used when CBC and HiGHS are absent.

    The search is deterministic: each pass takes the single improvement with
    the best objective, breaking ties by project id.
    """
    n_years = len(PLAN_YEARS) + (len(OVERFLOW_YEARS) if allow_overflow else 0)
    decisions = {p.project_id: published_decision(p, n_years) for p in catalog}
    caps = [int(round(limits.get(year, 0))) for year in PLAN_YEARS]

    def objective(choices: dict[str, Decision]) -> float:
        total = 0.0
        for project in catalog:
            decision = choices[project.project_id]
            if mode == "delay":
                total += project_costs(project, decision, n_years, risk_rate)["objective_usd"]
            elif project.annual:
                slip = slip_years(project, decision, n_years)
                total += project.risk_score * (slip + 2.0)
            else:
                total += project.risk_score * decision.start
        return total

    def feasible(choices: dict[str, Decision]) -> bool:
        totals = column_sums(catalog, choices, n_years)
        return all(totals[y] <= caps[y] + 1 for y in range(len(PLAN_YEARS)))

    menus = {p.project_id: _pattern_menu(p, n_years, allow_overflow) for p in catalog if p.annual}
    starts = {p.project_id: p.feasible_starts(n_years) for p in catalog if not p.annual}

    def consider(best, trial, tag):
        if not feasible(trial):
            return best
        value = objective(trial)
        # tag is a string so ties are stable
        if best is None or (value, tag) < (best[0], best[1]):
            return (value, tag, trial)
        return best

    improved = True
    passes = 0
    while improved and passes < 40:
        improved = False
        passes += 1
        current = objective(decisions)
        best = None
        for project in catalog:
            if project.annual:
                for index, shares in enumerate(menus[project.project_id]):
                    trial = dict(decisions)
                    trial[project.project_id] = Decision("shares", shares=list(shares))
                    best = consider(best, trial, f"{project.project_id}:{index}")
            else:
                for start in starts[project.project_id]:
                    trial = dict(decisions)
                    trial[project.project_id] = Decision("start", start=start)
                    best = consider(best, trial, f"{project.project_id}:{start}")
        # Pair a program shift with a project start, so cash can trade places.
        annuals = [p for p in catalog if p.annual]
        movables = [p for p in catalog if not p.annual and not p.pinned]
        for program in annuals:
            for index, shares in enumerate(menus[program.project_id]):
                for project in movables:
                    for start in starts[project.project_id]:
                        trial = dict(decisions)
                        trial[program.project_id] = Decision("shares", shares=list(shares))
                        trial[project.project_id] = Decision("start", start=start)
                        best = consider(best, trial, f"{program.project_id}:{index}|{project.project_id}:{start}")
        if best is not None and best[0] < current - 0.5:
            decisions = best[2]
            improved = True
    return decisions


def choose(
    catalog: list[Project],
    limits: dict[str, int],
    mode: str,
    risk_rate: float,
    seed: int,
    allow_overflow: bool,
) -> tuple[dict[str, Decision], str]:
    decisions, solver = solve_milp(catalog, limits, mode, risk_rate, seed, allow_overflow)
    if decisions is not None:
        # Reject a solution that blows through a year. Fall back if it does.
        totals = column_sums(catalog, decisions, len(PLAN_YEARS) + (len(OVERFLOW_YEARS) if allow_overflow else 0))
        caps = [limits.get(year, 0) for year in PLAN_YEARS]
        if all(totals[y] <= caps[y] + 100 for y in range(len(PLAN_YEARS))):
            return decisions, solver
        solver = f"{solver} exceeded a cash limit"
    fallback = local_search(catalog, limits, mode, risk_rate, allow_overflow)
    note = "greedy-by-ratio local search"
    if solver:
        note = f"{note} ({solver})"
    return fallback, note


def fy_label(index: int) -> str:
    if index < len(PLAN_YEARS):
        return PLAN_YEARS[index]
    extra = index - len(PLAN_YEARS)
    if extra < len(OVERFLOW_YEARS):
        return OVERFLOW_YEARS[extra]
    return f"FY{27 + index}"


def row_for(
    project: Project,
    decision: Decision,
    n_years: int,
    risk_rate: float,
) -> dict:
    vector = spend_vector(project, decision, n_years)
    costs = project_costs(project, decision, n_years, risk_rate)
    spend = {}
    net = {}
    net_ratio = (project.net_city_usd / project.escalated_usd) if project.escalated_usd else 1.0
    for i, dollars in enumerate(vector):
        if dollars <= 0 and i >= len(PLAN_YEARS):
            continue
        if i >= n_years:
            break
        label = fy_label(i)
        if i < len(PLAN_YEARS) or dollars > 0:
            spend[label] = int(dollars)
            net[label] = int(round(dollars * net_ratio))
    # Keep the five plan years even when a project spends $0, so columns line up.
    for i, label in enumerate(PLAN_YEARS):
        spend.setdefault(label, 0)
        net.setdefault(label, 0)
    active = [i for i, dollars in enumerate(vector) if dollars > 0]
    if decision.kind == "start":
        start = decision.start
        end = start + project.duration() - 1
    elif active:
        start, end = active[0], active[-1]
    else:
        start, end = 0, len(PLAN_YEARS) - 1
    slip = costs["slip_years"]
    return {
        "project_id": project.project_id,
        "project_name": project.project_name,
        "school_name": project.school_name,
        "building_id": project.building_id,
        "start_fy": fy_label(start),
        "end_fy": fy_label(end),
        "spend_by_fy": {k: spend[k] for k in list(PLAN_YEARS) + [fy_label(i) for i in range(len(PLAN_YEARS), n_years)] if k in spend},
        "net_city_cost_by_fy": {k: net[k] for k in spend},
        "slip_years": round(slip, 2) if project.annual else int(round(slip)),
        "delay_cost_usd": int(round(costs["delay_cost_usd"])),
        "risk_exposure_usd": int(round(costs["risk_exposure_usd"])),
        "pinned": project.pinned,
        "lane": project.lane,
        "risk_rank": project.risk_rank,
        "risk_score": round(project.risk_score, 2),
        "schedule_class": project.schedule_class,
        "publish_status": project.publish_status,
    }


def summarize(rows: list[dict], limits: dict[str, int]) -> dict:
    spend = {year: 0 for year in PLAN_YEARS}
    net = {year: 0 for year in PLAN_YEARS}
    overflow_spend = 0
    for row in rows:
        for year, dollars in row["spend_by_fy"].items():
            if year in spend:
                spend[year] += dollars
            else:
                overflow_spend += dollars
        for year, dollars in row["net_city_cost_by_fy"].items():
            if year in net:
                net[year] += dollars
    delay = sum(row["delay_cost_usd"] for row in rows)
    exposure = sum(row["risk_exposure_usd"] for row in rows)
    slipped = [
        {
            "project_id": row["project_id"],
            "project_name": row["project_name"],
            "slip_years": row["slip_years"],
            "delay_cost_usd": row["delay_cost_usd"],
        }
        for row in rows
        if row["slip_years"] > 0.05
    ]
    slipped.sort(key=lambda item: (-item["delay_cost_usd"], item["project_id"]))
    pulled = [
        {
            "project_id": row["project_id"],
            "project_name": row["project_name"],
            "slip_years": row["slip_years"],
            "delay_cost_usd": row["delay_cost_usd"],
        }
        for row in rows
        if row["slip_years"] < -0.05
    ]
    pulled.sort(key=lambda item: (item["delay_cost_usd"], item["project_id"]))
    peak_year = max(PLAN_YEARS, key=lambda year: spend[year])
    over = {
        year: max(0, spend[year] - int(limits.get(year, 0)))
        for year in PLAN_YEARS
    }
    # Nearest-dollar rounding can move a few tens of dollars between years.
    return {
        "total_delay_cost_usd": int(delay),
        "total_risk_exposure_usd": int(exposure),
        "objective_usd": int(delay + exposure),
        "peak_year_spend_usd": int(spend[peak_year]),
        "peak_year": peak_year,
        "spend_by_fy": spend,
        "net_city_cost_by_fy": net,
        "overflow_spend_usd": int(overflow_spend),
        "projects_slipped_count": len(slipped),
        "projects_pulled_forward_count": len(pulled),
        "projects_slipped": slipped,
        "projects_pulled_forward": pulled,
        "within_cash_limits": all(value <= 100 for value in over.values()),
        "over_limit_usd": {year: value for year, value in over.items() if value > 100},
    }


def catalog_entry(project: Project) -> dict:
    return {
        "project_id": project.project_id,
        "project_name": project.project_name,
        "school_name": project.school_name,
        "building_id": project.building_id,
        "neighborhood": project.neighborhood,
        "publish_status": project.publish_status,
        "schedule_class": project.schedule_class,
        "project_type": project.project_type,
        "lane": project.lane,
        "pinned": project.pinned,
        "pin_reason": project.pin_reason,
        "preferred_start_fy": PLAN_YEARS[project.preferred_start] if not project.annual else "FY27",
        "duration_years": 5 if project.annual else project.duration(),
        "curve": [round(s, 4) for s in project.curve],
        "capital_plan_usd": project.capital_usd,
        "escalated_usd": project.escalated_usd,
        "net_city_cost_usd": project.net_city_usd,
        "expended_usd": project.expended_usd,
        "risk_score": round(project.risk_score, 2),
        "risk_rank": project.risk_rank,
        "risk_tier": project.risk_tier,
        "safety_annual": project.safety_annual,
        "msba_in_pipeline": project.msba_in_pipeline,
        "cost_of_delay_usd": {
            "1yr": int(round(project.c1)),
            "3yr": int(round(project.c3)),
            "5yr": int(round(project.c5)),
        },
    }


def _order_rows(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: (row["risk_rank"], row["project_id"]))


def build_schedule(
    catalog: list[Project],
    decisions: dict[str, Decision],
    limits: dict[str, int],
    risk_rate: float,
    n_years: int,
) -> tuple[list[dict], dict]:
    rows = _order_rows([row_for(p, decisions[p.project_id], n_years, risk_rate) for p in catalog])
    return rows, summarize(rows, limits)


def assumptions() -> list[str]:
    return [
        "The FY27–FY31 capital plan file, and the FY24, FY25, and FY26 history files, have a total budget and an amount already expended. They do not have a column for each fiscal year. The annual cash limit used here is the published phasing: each project is placed from its publish_status, district programs are split evenly, and the resulting year-by-year escalated cash is the limit. An even split of the same escalated total is stored as an alternative.",
        "Cash in the bars is the escalated project total from output/cost_model.json, spread over the job. It is not re-escalated when the start year moves. The cost of moving is the cost-of-delay line from that same file, which already includes the city's share of further escalation, so the two are not added together inside the bar.",
        "A repair is spread over 2 fiscal years (40 percent, then 60). A renovation is spread over 3 years (20, 50, 30). A new building not yet started is spread over 5 years (10, 18, 34, 24, 14). A study or design line is spread over 2 years (45, 55). Work already in construction is front-loaded, because the job is underway: repairs 70/30, renovations 45/35/20, and White Stadium 35/30/22/13 over four years. These shapes are a planning judgment. The lengths follow the durations in costmodel/METHOD.md.",
        "In Construction starts in FY27 and is pinned. In Design construction starts in FY28 (the cost model's calendar-2028 construction start) and is pinned. A study line already in design, or a study already underway, starts in FY27 and is pinned, because that line is the study itself. Study Underway construction, which is Madison Park and the Kennedy Academy envelope, prefers FY29 and can move. To Be Scheduled prefers FY30. A new project prefers FY29. New and to-be-scheduled projects can move.",
        "District programs (publish_status Annual Program) are split evenly in the published schedule. The optimizer may change the mix, but no program can put more than half its budget in one year. Radiator covers, drinking water, cameras, elevators, and security-and-life-safety keep at least 10 percent of their budget in each of the five years.",
        "Delay for a whole project uses the cost model's 1-year, 3-year, and 5-year figures, with a straight line between them. Starting a year early is counted as a savings equal to the one-year figure. Delay for a district program is the one-year figure times how far the dollar-weighted middle of the program moves from FY29.",
        "Risk-weighted exposure adds, for each year a project is late, 2 percent of its capital-plan budget times its risk score divided by 100. Early starts do not get this term. The 2 percent is a planning judgment so a high-risk building is not slipped only because its dollar delay is small. It is not a bid.",
        "Net city cost each year is that year's escalated spend times the project's net-to-escalated ratio. The MSBA share is spread with the spending. In practice the grant arrives on MSBA's audit calendar, not with each construction invoice.",
        "Dollars already expended are reported and are not subtracted, matching the cost model. The near-term bars are therefore a little higher than the cash still to be appropriated.",
        "The 10 percent cut keeps every pinned project whole. The reduction is taken from district programs and from projects that have not started. Work that no longer fits in FY27–FY31 can slip into FY32–FY34. Those later years are outside this appropriation.",
        "The solver is PuLP with CBC, one thread, random seed 2026. If CBC is missing, PuLP uses HiGHS. If neither is available, a deterministic local search swaps start years and program shapes. A one-dollar-per-year tie-break, and a one-hundredth-of-one-percent preference for an even program, keep the result from shuffling when the delay dollars are the same.",
    ]


def data_problems(extra: list[str], expended: int) -> list[str]:
    problems = [
        "PUBLIC_capital_plan_fy27.csv and capital_plan_history/PUBLIC_capital_plan_fy24.csv, fy25, and fy26 have no fiscal-year spending columns. Annual limits are inferred from publish_status. They are not a published appropriation by year.",
        "docs/PUBLIC_msba_estimated_bid_dates_2026-10.pdf has no extractable text, so MSBA bid years could not be read. Projects are pinned from publish_status (In Construction and In Design), not from a bid date. Being on the MSBA list, by itself, does not pin a project.",
        f"About ${expended:,.0f} is already expended across the 39 projects. It is included in the escalated total and spread with the rest of the job, because the cost model does not subtract it. A cash-flow that staff will appropriate should take expended off the top before using these bars as a request.",
        "Some of the delay dollars are simulated emergency-repair work orders. The cost model marks those slices is_simulated. Escalation, energy, and BERDO inside the same total are not simulated. This schedule does not split the delay dollar back into those slices.",
    ]
    problems.extend(extra)
    return problems


def headline(published_summary: dict, optimized_summary: dict) -> tuple[str, int]:
    savings = int(published_summary["total_delay_cost_usd"] - optimized_summary["total_delay_cost_usd"])
    if savings > 0:
        text = (
            f"Optimized sequencing saves ${savings:,.0f} in escalation and delay "
            "vs the published order, at the same annual cash."
        )
    elif savings < 0:
        text = (
            f"Optimized sequencing is ${abs(savings):,.0f} higher in escalation and delay "
            "than the published order at these cash limits."
        )
    else:
        text = (
            "Optimized sequencing saves $0 in escalation and delay vs the published order, "
            "at the same annual cash. The published timing is already the lowest-delay schedule that fits."
        )
    return text, savings


def run_bundle(
    catalog: list[Project],
    limits: dict[str, int],
    risk_rate: float,
    seed: int,
    cut: float,
    include_cut: bool = True,
) -> dict:
    n_plan = len(PLAN_YEARS)
    published = {p.project_id: published_decision(p, n_plan) for p in catalog}
    published_rows, published_summary = build_schedule(catalog, published, limits, risk_rate, n_plan)

    risk_decisions, risk_solver = choose(catalog, limits, "risk", risk_rate, seed, allow_overflow=False)
    risk_rows, risk_summary = build_schedule(catalog, risk_decisions, limits, risk_rate, n_plan)

    opt_decisions, opt_solver = choose(catalog, limits, "delay", risk_rate, seed, allow_overflow=False)
    opt_rows, opt_summary = build_schedule(catalog, opt_decisions, limits, risk_rate, n_plan)

    schedules = {
        "published": published_rows,
        "risk_first": risk_rows,
        "optimized": opt_rows,
    }
    summary = {
        "published": published_summary,
        "risk_first": risk_summary,
        "optimized": opt_summary,
    }
    solvers = {"published": "status phasing", "risk_first": risk_solver, "optimized": opt_solver}
    text, savings = headline(published_summary, opt_summary)

    if include_cut:
        pinned = pinned_spend(catalog, n_plan)
        reduced, cut_note = cut_limits(limits, pinned, cut)
        cut_decisions, cut_solver = choose(
            catalog, reduced, "delay", risk_rate, seed, allow_overflow=True
        )
        n_long = n_plan + len(OVERFLOW_YEARS)
        cut_rows, cut_summary = build_schedule(catalog, cut_decisions, reduced, risk_rate, n_long)
        # Slip versus the optimized (full-budget) schedule, not only versus published.
        opt_slip = {row["project_id"]: row["slip_years"] for row in opt_rows}
        opt_delay = {row["project_id"]: row["delay_cost_usd"] for row in opt_rows}
        moved = []
        for row in cut_rows:
            delta_slip = round(row["slip_years"] - opt_slip[row["project_id"]], 2)
            delta_delay = int(row["delay_cost_usd"] - opt_delay[row["project_id"]])
            if delta_slip > 0.05 or delta_delay > 1000:
                moved.append(
                    {
                        "project_id": row["project_id"],
                        "project_name": row["project_name"],
                        "slip_years": row["slip_years"],
                        "slip_years_vs_optimized": delta_slip,
                        "added_delay_cost_usd": delta_delay,
                    }
                )
        moved.sort(key=lambda item: (-item["added_delay_cost_usd"], item["project_id"]))
        cut_summary["versus_optimized"] = {
            "added_delay_cost_usd": int(cut_summary["total_delay_cost_usd"] - opt_summary["total_delay_cost_usd"]),
            "projects_that_slip_further": moved,
            "cut_note": cut_note,
            "cash_limits_by_fy": reduced,
        }
        schedules["cut_10pct"] = cut_rows
        summary["cut_10pct"] = cut_summary
        solvers["cut_10pct"] = cut_solver
    return {
        "cash_limits_by_fy": limits,
        "schedules": schedules,
        "summary": summary,
        "solvers": solvers,
        "headline": text,
        "savings_vs_published_usd": savings,
    }


def build_document(
    root: Path | None = None,
    risk_rate: float = DEFAULT_RISK_RATE,
    seed: int = DEFAULT_SEED,
    cut: float = 0.10,
    active_preset: str = "published_phasing",
    custom_limits: dict[str, int] | None = None,
    with_alternative: bool = True,
) -> dict:
    catalog, load_problems = load_catalog(root)
    phasing = published_limits(catalog)
    even = even_limits(catalog)
    if custom_limits is not None:
        limits = {year: int(custom_limits[year]) for year in PLAN_YEARS}
        basis = "custom"
    elif active_preset == "even":
        limits = even
        basis = "even"
    else:
        limits = phasing
        basis = "published_phasing"

    active = run_bundle(catalog, limits, risk_rate, seed, cut, include_cut=True)
    alternative = None
    if with_alternative and basis != "even":
        alternative = run_bundle(catalog, even, risk_rate, seed, cut, include_cut=False)
        alternative["basis"] = "even"
        alternative["note"] = (
            "Even split of the escalated total, one fifth each year. "
            "The published status schedule often does not fit this shape, because work already "
            "in construction is lumpy. within_cash_limits on that schedule says so."
        )

    expended = sum(p.expended_usd for p in catalog)
    document = {
        "generated_at": iso_now(),
        "horizon": list(PLAN_YEARS),
        "cash_limits_by_fy": active["cash_limits_by_fy"],
        "cash_limits_basis": basis,
        "cash_limit_presets": {
            "published_phasing": phasing,
            "even": even,
        },
        "risk_rate": risk_rate,
        "seed": seed,
        "solver": active["solvers"],
        "headline": active["headline"],
        "savings_vs_published_usd": active["savings_vs_published_usd"],
        "schedules": active["schedules"],
        "summary": active["summary"],
        "catalog": [catalog_entry(p) for p in catalog],
        "assumptions": assumptions(),
        "data_problems": data_problems(load_problems, expended),
    }
    if alternative is not None:
        document["alternatives"] = {"even_split": alternative}
    if custom_limits is not None:
        document["data_problems"].append(
            "This file was built with cash limits supplied on the command line. "
            "They replace the published-phasing limits for every schedule in the file."
        )
    return document
