"""Tests for the CSV parsing and row conversion in minerpay.export.
Run with: python -m unittest discover -s tests -v"""
import csv
import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(
    __file__))))

from minerpay import export


class TestParsing(unittest.TestCase):
    def test_parse_float(self):
        self.assertEqual(export.parse_float("1.5"), 1.5)
        self.assertEqual(export.parse_float("0.0"), 0.0)
        self.assertIsNone(export.parse_float(""))
        self.assertIsNone(export.parse_float(None))
        self.assertEqual(export.parse_float("inf"), math.inf)

    def test_parse_bool(self):
        self.assertTrue(export.parse_bool("True"))
        self.assertFalse(export.parse_bool("False"))
        self.assertIsNone(export.parse_bool(""))

    def test_parse_int(self):
        self.assertEqual(export.parse_int("137"), 137)
        self.assertIsNone(export.parse_int(""))


def csv_row(**overrides):
    row = {
        "netuid": "7", "is_root": "False", "burn_pct": "12.5",
        "burn_trap": "False", "emission_enabled": "True",
        "tempo_blocks": "360", "alpha_price_tao": "0.01",
        "participant_emission_tao_day": "100.0",
        "miner_pool_gross_tao_day": "41.0",
        "miner_pool_burn_adjusted_tao_day": "35.875",
        "miner_emission_observed_tao_day": "35.0",
        "model_ratio_observed_over_adjusted": "0.976",
        "n_uids": "128", "max_uids": "256", "subnet_full": "False",
        "n_miner_uids": "100", "n_participating_miners": "40",
        "n_paid_miners": "38", "median_miner_tao_day": "0.5",
        "median_all_miner_uids_tao_day": "0.1",
        "median_paid_miner_tao_day": "0.6",
        "top_quartile_miner_tao_day": "1.2",
        "registration_burn_tao": "0.25", "break_even_days": "0.5",
        "immunity_period_blocks": "5000",
        "lowest_nonimmune_miner_tao_day": "0.05",
    }
    row.update(overrides)
    return row


class TestRowToSubnet(unittest.TestCase):
    def test_healthy_row_is_green(self):
        s = export.row_to_subnet(csv_row())
        self.assertEqual(s["netuid"], 7)
        self.assertEqual(s["verdict"], "green")
        self.assertFalse(s["zero_pay"])
        self.assertFalse(s["break_even_never"])
        self.assertEqual(s["break_even_days"], 0.5)

    def test_zero_pay_flag(self):
        s = export.row_to_subnet(csv_row(
            median_all_miner_uids_tao_day="0.0"))
        self.assertTrue(s["zero_pay"])
        self.assertEqual(s["verdict"], "amber")

    def test_infinite_break_even_becomes_flag(self):
        s = export.row_to_subnet(csv_row(
            median_miner_tao_day="0.0", break_even_days="inf"))
        self.assertIsNone(s["break_even_days"])
        self.assertTrue(s["break_even_never"])
        self.assertEqual(s["verdict"], "red")

    def test_empty_cells_become_none(self):
        s = export.row_to_subnet(csv_row(
            n_participating_miners="0", median_miner_tao_day="",
            median_all_miner_uids_tao_day="0.0",
            median_paid_miner_tao_day="",
            top_quartile_miner_tao_day="", break_even_days=""))
        self.assertIsNone(s["median_miner_tao_day"])
        self.assertIsNone(s["break_even_days"])
        self.assertFalse(s["break_even_never"])
        self.assertEqual(s["verdict"], "red")


class TestBuildPayloadMeta(unittest.TestCase):
    """The app freshness stamp is rendered from the payload meta,
    so the meta must carry the snapshot block and pull time through
    from pull_meta.json unchanged."""

    def test_meta_carries_block_and_timestamp(self):
        row = csv_row()
        pull_meta = {
            "block_number": 9686876,
            "block_hash": "0xabc",
            "pulled_at_utc": "2026-12-09T20:05:24+00:00",
            "endpoint": "wss://example.invalid",
            "blocks_per_day": 7200.0,
            "owner_cut_fraction": 0.18,
        }
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "table.csv")
            meta_path = os.path.join(tmp, "pull_meta.json")
            with open(csv_path, "w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
                writer.writeheader()
                writer.writerow(row)
            with open(meta_path, "w") as fh:
                json.dump(pull_meta, fh)
            payload = export.build_payload(csv_path, meta_path)
        self.assertEqual(payload["meta"]["block_number"], 9686876)
        self.assertEqual(payload["meta"]["pulled_at_utc"],
                         "2026-12-09T20:05:24+00:00")
        self.assertEqual(payload["meta"]["counts"]["subnets_total"], 1)


if __name__ == "__main__":
    unittest.main()
