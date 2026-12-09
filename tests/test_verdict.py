"""Tests for the traffic light verdict in minerpay.verdict. Run
with: python -m unittest discover -s tests -v"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))))

from minerpay import verdict


def light(**overrides):
    args = dict(is_root=False, burn_trap=False, burn_pct=10.0,
                n_participating=5, median_participating=1.0,
                median_all=0.5, break_even=30.0)
    args.update(overrides)
    return verdict.traffic_light(**args)


class TestTrafficLight(unittest.TestCase):
    def test_root_is_na(self):
        v, _ = light(is_root=True, burn_trap=False, n_participating=0,
                     median_participating=None, median_all=0.0,
                     break_even=None)
        self.assertEqual(v, verdict.NA)

    def test_burn_trap_is_red(self):
        v, reason = light(burn_trap=True, burn_pct=100.0)
        self.assertEqual(v, verdict.RED)
        self.assertIn("Burn trap", reason)

    def test_burn_trap_beats_good_pay(self):
        # Subnet 57 in the Phase 1 pull: 100 percent burn, yet its
        # one scored miner was paid. The trap flag still wins,
        # because the burn setting says what the owner intends.
        v, _ = light(burn_trap=True, burn_pct=100.0,
                     n_participating=1, median_participating=12.93,
                     median_all=12.93, break_even=0.0)
        self.assertEqual(v, verdict.RED)

    def test_no_participating_is_red(self):
        v, _ = light(n_participating=0, median_participating=None,
                     median_all=0.0, break_even=None)
        self.assertEqual(v, verdict.RED)

    def test_zero_median_participating_is_red(self):
        v, _ = light(median_participating=0.0, median_all=0.0,
                     break_even=math.inf)
        self.assertEqual(v, verdict.RED)

    def test_zero_median_all_is_amber(self):
        v, _ = light(median_all=0.0)
        self.assertEqual(v, verdict.AMBER)

    def test_slow_break_even_is_amber(self):
        v, _ = light(break_even=810.0)
        self.assertEqual(v, verdict.AMBER)

    def test_infinite_break_even_is_amber_when_medians_pay(self):
        v, _ = light(break_even=math.inf)
        self.assertEqual(v, verdict.AMBER)

    def test_healthy_subnet_is_green(self):
        v, _ = light()
        self.assertEqual(v, verdict.GREEN)

    def test_break_even_exactly_one_year_is_green(self):
        v, _ = light(break_even=365.0)
        self.assertEqual(v, verdict.GREEN)

    def test_labels_cover_all_verdicts(self):
        for v in (verdict.GREEN, verdict.AMBER, verdict.RED,
                  verdict.NA):
            self.assertIn(v, verdict.VERDICT_LABELS)


if __name__ == "__main__":
    unittest.main()
