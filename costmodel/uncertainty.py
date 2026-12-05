"""Seeded Monte Carlo ranges around the point-estimate cost model.

The point estimates in output/cost_model.json are left as they are.
This module only adds range, top_drivers, and a plan-level uncertainty block.
NumPy is the only extra library. Charts are plain SVG.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

DRAWS = 5000
SEED = 20261205
ENVELOPE_USD = 579_188_087

# Triangular school-construction escalation.
# Low: MSBA FY26 planning assumption, 3.25 percent.
# Mode: U.S. Commerce new school buildings index, +5.1 percent to July 2026.
# High: 7 percent, inside the 2 to 14 percent annual ENR Building Cost Index
# changes for 2019-2023 cited by the Massachusetts Debt Affordability Committee
# (FY25 recommendation, December 15, 2023). Seven percent is a judgment inside
# that published history, above the mode and below the 2022 spike.
ESC_LOW = 0.0325
ESC_MODE = 0.051
ESC_HIGH = 0.07
ESC_HIGH_SOURCE = (
    "High of 7 percent is a planning judgment inside the annual ENR Building Cost Index "
    "changes cited by the Massachusetts Debt Affordability Committee, FY25 recommendation "
    "to the Governor, December 15, 2023: about 2 percent (2019), 4 percent (2020), "
    "9 percent (2021), 14 percent (2022), and 3 percent (2023). "
    "https://www.mass.gov/doc/attachment-to-the-fy25-recommendation-to-the-governor/download"
)

# AACE International Recommended Practice 18R-97, Cost Estimate Classification
# System, publishes accuracy bands by class rather than a single number.
# The endpoints below are judgments that sit inside those classes.
# https://web.aacei.org/docs/default-source/toc/toc_18r-97.pdf
CONTINGENCY = {
    "new_construction": {
        "low": -0.15,
        "mode": 0.0,
        "high": 0.30,
        "label": "New-building contingency",
        "source": (
            "Judgment inside AACE 18R-97 Class 4 (concept/study: low about -15 to -30 percent, "
            "high about +20 to +50 percent). Endpoints used: -15 percent and +30 percent, mode at the capital-plan figure."
        ),
    },
    "major_renovation": {
        "low": -0.05,
        "mode": 0.0,
        "high": 0.25,
        "label": "Major-renovation contingency",
        "source": (
            "Judgment inside AACE 18R-97 Class 3 (budget authorization: low about -10 to -20 percent, "
            "high about +10 to +30 percent). Occupied renovations run to the high side. Endpoints used: -5 percent and +25 percent."
        ),
    },
    "systems_repair": {
        "low": -0.05,
        "mode": 0.0,
        "high": 0.15,
        "label": "Systems-repair contingency",
        "source": (
            "Judgment inside AACE 18R-97 Class 2 (detailed estimate: low about -5 to -15 percent, "
            "high about +5 to +20 percent). A roof, window, or HVAC package is more defined than a renovation. "
            "Endpoints used: -5 percent and +15 percent."
        ),
    },
    "program": {
        "low": -0.10,
        "mode": 0.0,
        "high": 0.20,
        "label": "Program-allowance contingency",
        "source": (
            "Judgment for a district spending allowance (cameras, technology, a reserve) rather than a bid. "
            "Anchored to AACE 18R-97 Class 3. Endpoints used: -10 percent and +20 percent."
        ),
    },
    "in_construction": {
        "low": -0.05,
        "mode": 0.0,
        "high": 0.15,
        "label": "In-construction contingency",
        "source": (
            "The FY27 plan already marks the project In Construction, so the band is tightened toward "
            "AACE 18R-97 Class 1 (bid/construction: high about +3 to +15 percent). Endpoints used: -5 percent and +15 percent."
        ),
    },
}

# Extra years added to the construction midpoint. Mode is not always zero:
# the point estimate itself still uses zero slip. The distribution says delay is more likely than an early finish.
SLIP = {
    "new_construction": (0.0, 0.5, 2.0),
    "major_renovation": (0.0, 0.5, 2.0),
    "systems_repair": (0.0, 0.25, 1.5),
    "program": (0.0, 0.25, 1.0),
    "in_construction": (0.0, 0.0, 1.0),
}
SLIP_SOURCE = (
    "Judgment. The high is 0 to 2 years by scope: 2 years for a new building or major renovation "
    "(about half of a 4.5-year new-building duration), 1.5 years for a systems repair, 1 year for a program allowance, "
    "and 1 year with the mode at zero once the plan says In Construction. The point estimate adds no slip."
)

SHARE_SHOCK = 0.20
SHARE_SOURCE = (
    "Judgment. The energy and BERDO shares (70, 55, 50, or 25 percent of the gap) move together by plus or minus 20 percent relative. "
    "A 70 percent share is drawn between 56 and 84 percent."
)

# Chance the Accelerated Repair reserve is actually invited. It is budgeted as MSBA
# but it is not on the pipeline list. Half is a midpoint judgment, not a historical rate.
P_INVITE = 0.50
INVITE_SOURCE = (
    "Judgment of 50 percent. The $50 million line is a reserve for future Accelerated Repair invitations, "
    "not a project MSBA has invited. Until an invitation, the reimbursement in these draws is zero. "
    "MSBA invitation is discretionary (963 CMR 2.00 and the MassInc 2025 report in context/). "
    "Fifty percent is the midpoint used here, not a counted success rate."
)

MSBA_BAND_SOURCE = (
    "963 CMR 2.10. Maintenance incentive up to 2 points can be added or rescinded. "
    "A Core renovation can still be awarded up to 5 points for reusing a building. "
    "No rate is taken above 80 percent or below the 31-point statutory floor except when the project "
    "has not been invited, in which case the low end is zero. "
    "The June 2025 MSBA rate policy limits decreases after a feasibility agreement; the 2-point downside "
    "is the maintenance incentive, which the point estimate does not rely on."
)


def scope_class(spec: dict, status: str) -> str:
    if status == "In Construction":
        return "in_construction"
    if spec["project_type"] == "new_construction":
        return "new_construction"
    if spec["project_type"] == "major_renovation":
        return "major_renovation"
    if spec["schedule"] == "annual" and not spec["buildings"]:
        return "program"
    if spec["project_type"] == "other":
        return "program"
    return "systems_repair"


def rate_band(spec: dict) -> dict | None:
    msba = spec.get("msba")
    if not msba:
        return None
    posted = float(msba["rate"])
    upside = 0.05 if msba.get("program") == "Core" else 0.02
    downside = 0.02
    high = min(0.80, posted + upside)
    low = max(0.31, posted - downside)
    if not msba.get("in_pipeline"):
        low = 0.0
    return {
        "low": low,
        "mode": posted,
        "high": high,
        "not_invited": not msba.get("in_pipeline"),
    }


def _growth(rate, years):
    return np.power(1.0 + rate, np.maximum(years, 0.0))


def evaluate(case, esc, slip, cont, rate, shock):
    """Gross, net city cost, and 3-year cost of delay. Inputs may be scalars or arrays."""
    years = (case["midpoint"] - 2026.0) + slip
    gross = case["capital"] * (1.0 + cont) * _growth(esc, years)
    cap = case["cap_usd"]
    if cap:
        reimb = np.minimum(gross, cap) * rate
    else:
        reimb = gross * rate
    net = gross - reimb
    years_later = years + 3.0
    gross_later = case["capital"] * (1.0 + cont) * _growth(esc, years_later)
    if cap:
        reimb_later = np.minimum(gross_later, cap) * rate
    else:
        reimb_later = gross_later * rate
    city = (gross_later - reimb_later) - net
    city = np.maximum(city, 0.0)
    factor = 1.0 + shock
    if np.isscalar(slip):
        start = int(np.floor(case["midpoint"] + float(slip)))
        berdo = case["berdo_table"].get(start, 0.0) * factor
    else:
        starts = np.floor(case["midpoint"] + slip).astype(int)
        berdo = np.zeros(starts.shape, dtype=float)
        for year, value in case["berdo_table"].items():
            berdo = np.where(starts == year, value, berdo)
        berdo = berdo * factor
    delay = city + case["wo_3yr"] + case["energy_3yr"] * factor + berdo
    return gross, net, delay


def _pct(values) -> dict:
    p10, p50, p90 = np.percentile(values, [10, 50, 90])
    return {"p10": int(round(float(p10))), "p50": int(round(float(p50))), "p90": int(round(float(p90)))}


def _draw_rate(rng, band, n):
    if band is None:
        return np.zeros(n)
    if band["not_invited"]:
        invited = rng.random(n) < P_INVITE
        posted_low = max(0.31, band["mode"] - 0.02)
        invited_rate = rng.triangular(posted_low, band["mode"], band["high"], size=n)
        return np.where(invited, invited_rate, 0.0)
    return rng.triangular(band["low"], band["mode"], band["high"], size=n)


def _cases(internal):
    prepared = []
    for item in internal:
        spec = item["spec"]
        kind = scope_class(spec, item["status"])
        band = rate_band(spec)
        prepared.append(
            {
                "project_id": item["record"]["project_id"],
                "project_name": item["record"]["project_name"],
                "capital": float(item["capital"]),
                "midpoint": float(item["midpoint"]),
                "cap_usd": item["cap_usd"],
                "energy_3yr": float(item["energy_3yr"]),
                "wo_3yr": float(item["wo_3yr"]),
                "berdo_table": item["berdo_table"],
                "kind": kind,
                "cont": CONTINGENCY[kind],
                "slip": SLIP[kind],
                "rate_band": band,
                "posted_rate": 0.0 if band is None else band["mode"],
                "has_energy": float(item["energy_3yr"]) + sum(item["berdo_table"].values()) > 1.0,
            }
        )
    return prepared


def _base_metrics(case):
    rate = case["posted_rate"]
    gross, net, delay = evaluate(case, ESC_MODE, 0.0, 0.0, rate, 0.0)
    return float(gross), float(net), float(delay)


def _tornado(case):
    """One input at a time, from its low end to its high end. Others stay at the point estimate."""
    base_gross, base_net, base_delay = _base_metrics(case)
    band = case["rate_band"]
    rate_low = 0.0 if band is None else band["low"]
    rate_high = 0.0 if band is None else band["high"]
    slip_low, _slip_mode, slip_high = case["slip"]
    inputs = [
        (
            "escalation_rate",
            "Construction escalation rate",
            ESC_LOW,
            ESC_HIGH,
            "share per year",
            ESC_HIGH_SOURCE,
            lambda low, high: (
                evaluate(case, low, 0.0, 0.0, case["posted_rate"], 0.0),
                evaluate(case, high, 0.0, 0.0, case["posted_rate"], 0.0),
            ),
        ),
        (
            "midpoint_slip_years",
            "Construction midpoint slips later",
            slip_low,
            slip_high,
            "years",
            SLIP_SOURCE,
            lambda low, high: (
                evaluate(case, ESC_MODE, low, 0.0, case["posted_rate"], 0.0),
                evaluate(case, ESC_MODE, high, 0.0, case["posted_rate"], 0.0),
            ),
        ),
        (
            "contingency",
            case["cont"]["label"],
            case["cont"]["low"],
            case["cont"]["high"],
            "share of capital-plan budget",
            case["cont"]["source"],
            lambda low, high: (
                evaluate(case, ESC_MODE, 0.0, low, case["posted_rate"], 0.0),
                evaluate(case, ESC_MODE, 0.0, high, case["posted_rate"], 0.0),
            ),
        ),
        (
            "msba_reimbursement_rate",
            "MSBA reimbursement rate",
            rate_low,
            rate_high,
            "share of escalated cost",
            INVITE_SOURCE if band and band["not_invited"] else MSBA_BAND_SOURCE,
            lambda low, high: (
                evaluate(case, ESC_MODE, 0.0, 0.0, low, 0.0),
                evaluate(case, ESC_MODE, 0.0, 0.0, high, 0.0),
            ),
        ),
        (
            "energy_berdo_share",
            "Energy and BERDO share of the efficiency gap",
            -SHARE_SHOCK,
            SHARE_SHOCK,
            "relative change in the share",
            SHARE_SOURCE,
            lambda low, high: (
                evaluate(case, ESC_MODE, 0.0, 0.0, case["posted_rate"], low),
                evaluate(case, ESC_MODE, 0.0, 0.0, case["posted_rate"], high),
            ),
        ),
    ]
    drivers = []
    for key, label, low, high, unit, source, runner in inputs:
        (g0, n0, d0), (g1, n1, d1) = runner(low, high)
        n0, n1, d0, d1 = float(n0), float(n1), float(d0), float(d1)
        swing_net = int(round(n1 - n0))
        swing_delay = int(round(d1 - d0))
        if abs(swing_net) < 1000 and abs(swing_delay) < 1000:
            continue
        drivers.append(
            {
                "input": key,
                "label": label,
                "low": low,
                "high": high,
                "unit": unit,
                "source": source,
                "is_judgment": True,
                "swing_net_city_cost_usd": swing_net,
                "swing_cost_of_delay_3yr_usd": swing_delay,
                "net_at_low_usd": int(round(n0)),
                "net_at_high_usd": int(round(n1)),
                "delay_3yr_at_low_usd": int(round(d0)),
                "delay_3yr_at_high_usd": int(round(d1)),
            }
        )
    drivers.sort(
        key=lambda row: max(abs(row["swing_net_city_cost_usd"]), abs(row["swing_cost_of_delay_3yr_usd"])),
        reverse=True,
    )
    return drivers, base_gross, base_net, base_delay


def _simulate(cases, rng):
    n = len(cases)
    esc = rng.triangular(ESC_LOW, ESC_MODE, ESC_HIGH, size=DRAWS)
    gross = np.zeros((n, DRAWS))
    net = np.zeros((n, DRAWS))
    delay = np.zeros((n, DRAWS))
    for i, case in enumerate(cases):
        cont = rng.triangular(case["cont"]["low"], case["cont"]["mode"], case["cont"]["high"], size=DRAWS)
        slip = rng.triangular(*case["slip"], size=DRAWS)
        rate = _draw_rate(rng, case["rate_band"], DRAWS)
        shock = rng.uniform(-SHARE_SHOCK, SHARE_SHOCK, size=DRAWS)
        if not case["has_energy"]:
            shock = np.zeros(DRAWS)
        g, nt, d = evaluate(case, esc, slip, cont, rate, shock)
        gross[i] = g
        net[i] = nt
        delay[i] = d
    return gross, net, delay


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return sign + f"${abs(value):,.0f}"


def _svg(projects, drivers_by_id, ranges_by_id) -> str:
    width = 980
    row_h = 168
    height = 96 + row_h * len(projects)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#f7f5f2"/>',
        '<text x="32" y="32" font-family="Georgia, serif" font-size="20" fill="#1c1917">What moves the net cost to the city</text>',
        '<text x="32" y="54" font-family="ui-sans-serif, sans-serif" font-size="12" fill="#57534e">Five funded projects with the widest net-cost range. Each bar is that input at its low end and its high end.</text>',
        '<text x="32" y="70" font-family="ui-sans-serif, sans-serif" font-size="12" fill="#57534e">Other inputs stay at the point estimate. Five thousand draws, seed 20261205. The dashed line is the point estimate.</text>',
    ]
    for i, project in enumerate(projects):
        top = 86 + i * row_h
        pid = project["project_id"]
        rng = ranges_by_id[pid]["net_city_cost_usd"]
        drivers = drivers_by_id[pid][:4]
        parts.append(f'<text x="32" y="{top + 18}" font-family="ui-sans-serif, sans-serif" font-size="14" font-weight="600" fill="#1c1917">{_escape(project["project_name"])}</text>')
        parts.append(
            f'<text x="32" y="{top + 36}" font-family="ui-sans-serif, sans-serif" font-size="12" fill="#57534e">'
            f'{pid} · point estimate {_money(project["net_city_cost_usd"])} · P10–P90 {_money(rng["p10"])} to {_money(rng["p90"])}</text>'
        )
        if not drivers:
            continue
        values = []
        for driver in drivers:
            values.extend([driver["net_at_low_usd"], driver["net_at_high_usd"], project["net_city_cost_usd"]])
        lo, hi = min(values), max(values)
        span = max(hi - lo, 1)
        left, right = 300, 860
        plot_w = right - left
        base_x = left + (project["net_city_cost_usd"] - lo) / span * plot_w

        def x_of(value):
            return left + (value - lo) / span * plot_w

        parts.append(f'<line x1="{base_x:.1f}" y1="{top + 46}" x2="{base_x:.1f}" y2="{top + 150}" stroke="#1c1917" stroke-width="1" stroke-dasharray="3 3"/>')
        for j, driver in enumerate(drivers):
            y = top + 58 + j * 22
            x0 = x_of(driver["net_at_low_usd"])
            x1 = x_of(driver["net_at_high_usd"])
            bar_x = min(x0, x1)
            bar_w = max(abs(x1 - x0), 1.5)
            color = "#b45309" if abs(driver["swing_net_city_cost_usd"]) >= abs(driver["swing_cost_of_delay_3yr_usd"]) else "#0f766e"
            parts.append(f'<text x="292" y="{y + 10}" text-anchor="end" font-family="ui-sans-serif, sans-serif" font-size="11" fill="#44403c">{_escape(driver["label"])}</text>')
            parts.append(f'<rect x="{bar_x:.1f}" y="{y}" width="{bar_w:.1f}" height="14" rx="2" fill="{color}" opacity="0.9"/>')
            parts.append(
                f'<text x="960" y="{y + 11}" text-anchor="end" font-family="ui-sans-serif, sans-serif" font-size="10" fill="#44403c">'
                f'{_money(driver["swing_net_city_cost_usd"])}</text>'
            )
    parts.append(
        '<text x="32" y="' + str(height - 16) + '" font-family="ui-sans-serif, sans-serif" font-size="11" fill="#78716c">'
        "Amber bars are the inputs that move the net cost most. The dashed line is the point estimate. "
        "A negative swing means the high end of that input lowers the city cost (a higher MSBA rate). "
        "Repair-ticket dollars are held at the simulated point estimate and are not on these bars.</text>"
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _assumptions():
    return [
        {
            "key": "uncertainty_draws",
            "label": "Monte Carlo draws. One shared escalation rate per draw. Other inputs are drawn separately for each project.",
            "value": DRAWS,
            "unit": "draws",
            "source": f"NumPy Generator seed {SEED}. costmodel/uncertainty.py.",
            "is_simulated": False,
        },
        {
            "key": "uncertainty_seed",
            "label": "Random seed for the Monte Carlo",
            "value": SEED,
            "unit": "seed",
            "source": "Fixed so a rerun produces the same ranges.",
            "is_simulated": False,
        },
        {
            "key": "escalation_triangular",
            "label": "Escalation rate distribution. The point estimate still uses the mode, 5.1 percent.",
            "value": f"triangular low {ESC_LOW}, mode {ESC_MODE}, high {ESC_HIGH}",
            "unit": "share per year",
            "source": (
                "Low: MSBA Project Funding Level Policy memo, August 20, 2025, FY26 assumption 3.25 percent. "
                "Mode: ENR 3Q 2026 cost report, U.S. Commerce new school buildings index, +5.1 percent. "
                + ESC_HIGH_SOURCE
            ),
            "is_simulated": False,
        },
        {
            "key": "midpoint_slip",
            "label": "Extra years added to the construction midpoint, by scope",
            "value": "new and renovation triangular(0, 0.5, 2); systems triangular(0, 0.25, 1.5); program triangular(0, 0.25, 1); in construction triangular(0, 0, 1)",
            "unit": "years",
            "source": SLIP_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "contingency_by_scope",
            "label": "Design and construction contingency around the capital-plan figure. Mode is zero, so the point estimate is unchanged.",
            "value": "new -15%/+30%; major renovation -5%/+25%; systems -5%/+15%; program allowance -10%/+20%; in construction -5%/+15%",
            "unit": "share of capital-plan budget",
            "source": "Endpoints are judgments inside AACE International Recommended Practice 18R-97 class accuracy bands. See costmodel/METHOD.md.",
            "is_simulated": False,
        },
        {
            "key": "msba_rate_uncertainty",
            "label": "MSBA rate band. Invited projects vary by the maintenance points and, for Core renovations, the renovation points. A line that is not yet invited is zero unless the invitation draw succeeds.",
            "value": "invited: posted rate -2 points to +2 points (ARP) or +5 points (Core), floor 31 percent, cap 80 percent. Not invited: 0 with probability 0.5, otherwise the ARP band.",
            "unit": "share of escalated cost",
            "source": MSBA_BAND_SOURCE + " " + INVITE_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "energy_berdo_share_uncertainty",
            "label": "Relative band on the energy and BERDO share judgments",
            "value": SHARE_SHOCK,
            "unit": "share of the point-estimate share, plus or minus",
            "source": SHARE_SOURCE,
            "is_simulated": False,
        },
        {
            "key": "funded_list_envelope",
            "label": "Envelope the funded list is tested against, on gross escalated cost",
            "value": ENVELOPE_USD,
            "unit": "usd",
            "source": (
                "Unduplicated FY27 BPS capital-plan total. The same figure is budget_total_usd in output/allocation.json. "
                "The funded list is the project_id set in that file's funded array."
            ),
            "is_simulated": False,
        },
    ]


def apply_uncertainty(projects: list, internal: list, root: Path) -> dict:
    cases = _cases(internal)
    by_id = {case["project_id"]: case for case in cases}
    record_by_id = {item["record"]["project_id"]: item["record"] for item in internal}

    mismatches = []
    drivers_by_id = {}
    for case in cases:
        drivers, base_gross, base_net, base_delay = _tornado(case)
        drivers_by_id[case["project_id"]] = drivers
        record = record_by_id[case["project_id"]]
        if abs(base_gross - record["escalated_usd"]) > 2:
            mismatches.append(f"{case['project_id']} gross base {base_gross:.0f} vs {record['escalated_usd']}")
        if abs(base_net - record["net_city_cost_usd"]) > 2:
            mismatches.append(f"{case['project_id']} net base {base_net:.0f} vs {record['net_city_cost_usd']}")
        if abs(base_delay - record["cost_of_delay_usd"]["3yr"]) > 5:
            mismatches.append(
                f"{case['project_id']} delay base {base_delay:.0f} vs {record['cost_of_delay_usd']['3yr']}"
            )
    if mismatches:
        raise RuntimeError("Uncertainty base case does not match the point estimate:\n- " + "\n- ".join(mismatches))

    rng = np.random.default_rng(SEED)
    gross, net, delay = _simulate(cases, rng)

    ranges_by_id = {}
    for i, case in enumerate(cases):
        project_range = {
            "net_city_cost_usd": _pct(net[i]),
            "cost_of_delay_3yr_usd": _pct(delay[i]),
        }
        ranges_by_id[case["project_id"]] = project_range
        record_by_id[case["project_id"]]["range"] = project_range
        record_by_id[case["project_id"]]["top_drivers"] = drivers_by_id[case["project_id"]]

    funded_rows, funded_source = _funded_rows(root, [p["project_id"] for p in projects])
    index = {case["project_id"]: i for i, case in enumerate(cases)}
    missing = [pid for pid, _amount in funded_rows if pid not in index]
    if missing:
        raise RuntimeError("Funded project ids missing from the cost model: " + ", ".join(missing))
    funded_ids = [pid for pid, _amount in funded_rows]
    scales = []
    scale_notes = []
    for pid, amount in funded_rows:
        capital = by_id[pid]["capital"]
        if amount is None or capital <= 0:
            scale = 1.0
        else:
            scale = amount / capital
        scales.append(scale)
        if abs(scale - 1.0) > 0.001:
            scale_notes.append(
                {
                    "project_id": pid,
                    "fy27_capital_plan_usd": int(round(capital)),
                    "funded_amount_usd": int(round(amount)),
                    "scale": round(scale, 4),
                }
            )
    rows = [index[pid] for pid in funded_ids]
    scale_vec = np.array(scales, dtype=float)[:, None]
    sum_net = (net[rows] * scale_vec).sum(axis=0)
    sum_gross = (gross[rows] * scale_vec).sum(axis=0)
    sum_gross_fy27 = gross[rows].sum(axis=0)
    exceeds = float(np.mean(sum_gross > ENVELOPE_USD))
    exceeds_fy27 = float(np.mean(sum_gross_fy27 > ENVELOPE_USD))

    funded_set = set(funded_ids)
    width = []
    for project in projects:
        if project["project_id"] not in funded_set:
            continue
        span = project["range"]["net_city_cost_usd"]
        width.append((span["p90"] - span["p10"], project["project_id"]))
    width.sort(reverse=True)
    top_ids = [pid for _span, pid in width[:5]]
    top_projects = [record_by_id[pid] for pid in top_ids]
    chart_dir = root / "output" / "cost_model_charts"
    chart_dir.mkdir(parents=True, exist_ok=True)
    chart_path = chart_dir / "tornado.svg"
    chart_path.write_text(_svg(top_projects, drivers_by_id, ranges_by_id))

    point_gross = 0
    point_net = 0
    for pid, scale in zip(funded_ids, scales):
        point_gross += record_by_id[pid]["escalated_usd"] * scale
        point_net += record_by_id[pid]["net_city_cost_usd"] * scale
    plan = {
        "draws": DRAWS,
        "seed": SEED,
        "method": (
            "Five thousand draws. Escalation is one shared triangular draw for the whole plan in each draw. "
            "Contingency, midpoint slip, the MSBA rate, and the energy/BERDO share are drawn independently by project. "
            "Percentiles are nearest dollar. The point estimates elsewhere in this file are the mode of the inputs, with zero slip, and are not replaced by P50. "
            "The plan-level totals use the funded package: each project's draw is multiplied by allocation amount_usd divided by its FY27 capital-plan budget when those two differ."
        ),
        "funded_project_ids": funded_ids,
        "funded_source": funded_source,
        "funded_project_count": len(funded_ids),
        "funded_amount_adjustments": scale_notes,
        "envelope_usd": ENVELOPE_USD,
        "envelope_basis": "Unduplicated FY27 capital-plan total, the same figure as output/allocation.json budget_total_usd.",
        "point_estimate_gross_escalated_usd": int(round(point_gross)),
        "point_estimate_net_city_cost_usd": int(round(point_net)),
        "net_city_cost_usd": _pct(sum_net),
        "gross_escalated_usd": _pct(sum_gross),
        "probability_gross_escalated_exceeds_envelope": round(exceeds, 4),
        "fy27_budgets_only": {
            "gross_escalated_usd": _pct(sum_gross_fy27),
            "probability_gross_escalated_exceeds_envelope": round(exceeds_fy27, 4),
            "note": (
                "Same funded projects, with no scale-up of the six study lines. "
                "Their FY27 appropriations sum well below the envelope, so escalated gross stays under $579.2 million."
            ),
        },
        "tornado_project_ids": top_ids,
        "tornado_chart": "output/cost_model_charts/tornado.svg",
    }
    return {"assumptions": _assumptions(), "plan": plan}


def _funded_rows(root: Path, all_ids: list) -> tuple[list, str]:
    """Return (project_id, funded_amount_or_None). None means use the FY27 capital-plan budget."""
    path = root / "output" / "allocation.json"
    if not path.exists():
        return [(pid, None) for pid in all_ids], (
            "output/allocation.json was absent, so the funded list is every capital-plan project "
            "at its FY27 budget."
        )
    payload = json.loads(path.read_text())
    rows = payload.get("funded") or []
    funded = [(row["project_id"], float(row["amount_usd"])) for row in rows if row.get("project_id")]
    if not funded:
        return [(pid, None) for pid in all_ids], (
            "output/allocation.json had an empty funded list, so every capital-plan project is used."
        )
    return funded, (
        "output/allocation.json funded array. Where amount_usd differs from the FY27 capital-plan budget, "
        "the plan-level total scales that project's draws by amount_usd / capital_plan_usd. "
        "Those higher amounts are earlier published budgets Agent A charges for six study lines. "
        "Per-project ranges stay on the FY27 budget."
    )
