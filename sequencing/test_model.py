"""Checks that do not need the full capital plan."""

from __future__ import annotations

import unittest

from sequencing.model import (
    Decision,
    Project,
    apportion,
    delay_at,
    exposure_at,
    local_search,
    solve_milp,
)


def _project(**kwargs) -> Project:
    base = dict(
        project_id="CPS00001",
        project_name="Example",
        school_name="Example School",
        building_id="BPS-001",
        neighborhood="Roxbury",
        publish_status="To Be Scheduled",
        schedule_class="repair",
        project_type="systems_repair",
        lane="not_yet_scheduled",
        pinned=False,
        pin_reason="",
        preferred_start=2,
        curve=[0.40, 0.60],
        capital_usd=1_000_000,
        escalated_usd=1_000_000,
        net_city_usd=1_000_000,
        expended_usd=0,
        c1=100_000,
        c3=320_000,
        c5=560_000,
        risk_score=80,
        risk_rank=1,
        risk_tier="critical",
        safety_annual=False,
        msba_in_pipeline=False,
        annual=False,
    )
    base.update(kwargs)
    return Project(**base)


class DelayTests(unittest.TestCase):
    def test_knots(self):
        self.assertEqual(delay_at(0, 10, 40, 90), 0)
        self.assertEqual(delay_at(1, 10, 40, 90), 10)
        self.assertEqual(delay_at(3, 10, 40, 90), 40)
        self.assertEqual(delay_at(5, 10, 40, 90), 90)
        self.assertEqual(delay_at(-1, 10, 40, 90), -10)
        self.assertEqual(delay_at(2, 10, 40, 90), 25)
        self.assertEqual(delay_at(4, 10, 40, 90), 65)

    def test_exposure_is_only_for_lateness(self):
        self.assertEqual(exposure_at(-1, 50, 1_000_000, 0.02), 0)
        self.assertEqual(exposure_at(0, 50, 1_000_000, 0.02), 0)
        self.assertAlmostEqual(exposure_at(2, 50, 1_000_000, 0.02), 20_000)

    def test_apportion_sums(self):
        pieces = apportion([0.2, 0.5, 0.3], 100)
        self.assertEqual(sum(pieces), 100)
        self.assertEqual(pieces, [20, 50, 30])
        odd = apportion([1, 1, 1], 100)
        self.assertEqual(sum(odd), 100)


class SolverTests(unittest.TestCase):
    def test_high_delay_project_moves_earlier_when_cash_allows(self):
        urgent = _project(
            project_id="CPS00001",
            preferred_start=2,
            c1=500_000,
            c3=1_600_000,
            c5=2_800_000,
            escalated_usd=600_000,
            capital_usd=600_000,
            curve=[1.0],
        )
        quiet = _project(
            project_id="CPS00002",
            project_name="Quiet",
            preferred_start=0,
            risk_score=10,
            risk_rank=2,
            c1=1_000,
            c3=3_000,
            c5=5_000,
            escalated_usd=600_000,
            capital_usd=600_000,
            curve=[1.0],
        )
        # One slot of cash each year. Published puts quiet in FY27 and urgent in FY29.
        # The delay objective should swap them.
        limits = {"FY27": 600_000, "FY28": 600_000, "FY29": 600_000, "FY30": 0, "FY31": 0}
        decisions, solver = solve_milp([urgent, quiet], limits, "delay", 0.02, 2026, False)
        self.assertIsNotNone(decisions, solver)
        self.assertEqual(decisions["CPS00001"].start, 0)
        self.assertNotEqual(solver, "")

    def test_risk_mode_puts_higher_scores_ahead_of_smaller_budgets(self):
        big = _project(
            project_id="CPS00010",
            annual=True,
            schedule_class="annual",
            publish_status="Annual Program",
            lane="district_program",
            curve=[0.2, 0.2, 0.2, 0.2, 0.2],
            escalated_usd=5_000_000,
            capital_usd=5_000_000,
            net_city_usd=5_000_000,
            risk_score=80,
            risk_rank=1,
            c1=1,
            c3=3,
            c5=5,
        )
        small = _project(
            project_id="CPS00011",
            project_name="Smaller",
            annual=True,
            schedule_class="annual",
            publish_status="Annual Program",
            lane="district_program",
            curve=[0.2, 0.2, 0.2, 0.2, 0.2],
            escalated_usd=1_000_000,
            capital_usd=1_000_000,
            net_city_usd=1_000_000,
            risk_score=40,
            risk_rank=2,
            c1=1,
            c3=3,
            c5=5,
        )
        limits = {
            "FY27": 1_500_000,
            "FY28": 1_500_000,
            "FY29": 1_500_000,
            "FY30": 1_500_000,
            "FY31": 2_000_000,
        }
        decisions, solver = solve_milp([big, small], limits, "risk", 0.02, 2026, False)
        self.assertIsNotNone(decisions, solver)
        big_fy27 = decisions["CPS00010"].shares[0] * 5_000_000
        small_fy27 = decisions["CPS00011"].shares[0] * 1_000_000
        self.assertGreater(big_fy27, small_fy27)
        self.assertGreater(big_fy27, 1_000_000)

    def test_local_search_runs_without_a_solver_name(self):
        project = _project(curve=[1.0], escalated_usd=100, capital_usd=100, preferred_start=0)
        limits = {year: 100 if year == "FY27" else 0 for year in ["FY27", "FY28", "FY29", "FY30", "FY31"]}
        # Give the other years enough room that the search has a legal published point.
        limits = {year: 100 for year in ["FY27", "FY28", "FY29", "FY30", "FY31"]}
        choices = local_search([project], limits, "delay", 0.02, False)
        self.assertIsInstance(choices[project.project_id], Decision)


if __name__ == "__main__":
    unittest.main()
