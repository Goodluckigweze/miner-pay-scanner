"""Tests for the pure maths in minerpay.paymath. Run with:
python -m unittest discover -s tests -v"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))))

from minerpay import paymath


class TestFixedPoint(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(paymath.fixed_i32f32(0), 0.0)

    def test_one(self):
        self.assertEqual(paymath.fixed_i32f32(2 ** 32), 1.0)

    def test_known_chain_value(self):
        # MinerBurned bits read from netuid 1 on finney, block 9686506
        self.assertAlmostEqual(paymath.fixed_i32f32(2238632635),
                               0.52124, places=4)

    def test_u16_fraction(self):
        self.assertEqual(paymath.u16_fraction(65535), 1.0)
        self.assertAlmostEqual(paymath.u16_fraction(11796), 0.18,
                               places=2)


class TestBurnAdjustedEmission(unittest.TestCase):
    def test_no_burn(self):
        self.assertEqual(paymath.burn_adjusted_emission(100.0, 0.0),
                         100.0)

    def test_full_burn(self):
        self.assertEqual(paymath.burn_adjusted_emission(100.0, 1.0), 0.0)

    def test_half_burn(self):
        self.assertEqual(paymath.burn_adjusted_emission(100.0, 0.5), 50.0)

    def test_ninety_nine_percent_burn(self):
        self.assertAlmostEqual(
            paymath.burn_adjusted_emission(250.0, 0.99), 2.5)

    def test_invalid_fraction(self):
        with self.assertRaises(ValueError):
            paymath.burn_adjusted_emission(100.0, 1.5)
        with self.assertRaises(ValueError):
            paymath.burn_adjusted_emission(100.0, -0.1)


class TestBreakEvenDays(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(paymath.break_even_days(10.0, 2.0), 5.0)

    def test_fractional(self):
        self.assertAlmostEqual(paymath.break_even_days(0.5, 0.3),
                               1.6667, places=3)

    def test_zero_income_is_infinite(self):
        self.assertEqual(paymath.break_even_days(10.0, 0.0), math.inf)

    def test_zero_cost(self):
        self.assertEqual(paymath.break_even_days(0.0, 2.0), 0.0)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            paymath.break_even_days(-1.0, 2.0)


class TestBurnTrap(unittest.TestCase):
    def test_threshold(self):
        self.assertTrue(paymath.is_burn_trap(0.99))
        self.assertTrue(paymath.is_burn_trap(1.0))
        self.assertFalse(paymath.is_burn_trap(0.989))
        self.assertFalse(paymath.is_burn_trap(0.0))


class TestMedianAndPercentile(unittest.TestCase):
    def test_median_odd(self):
        self.assertEqual(paymath.median([3.0, 1.0, 2.0]), 2.0)

    def test_median_even(self):
        self.assertEqual(paymath.median([1.0, 2.0, 3.0, 4.0]), 2.5)

    def test_median_with_zeros(self):
        self.assertEqual(paymath.median([0.0, 0.0, 5.0]), 0.0)

    def test_median_empty(self):
        with self.assertRaises(ValueError):
            paymath.median([])

    def test_percentile_quartiles(self):
        data = [1.0, 2.0, 3.0, 4.0]
        self.assertEqual(paymath.percentile(data, 0), 1.0)
        self.assertEqual(paymath.percentile(data, 50), 2.5)
        self.assertEqual(paymath.percentile(data, 75), 3.25)
        self.assertEqual(paymath.percentile(data, 100), 4.0)

    def test_percentile_single(self):
        self.assertEqual(paymath.percentile([7.0], 75), 7.0)

    def test_percentile_empty(self):
        with self.assertRaises(ValueError):
            paymath.percentile([], 75)


if __name__ == "__main__":
    unittest.main()
