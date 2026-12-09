"""Export the scanner table to the web app data files.

Reads data/subnet_miner_pay.csv and data/pull_meta.json (both
written by minerpay.scanner) and writes:

- app/data.json: the table plus snapshot meta, for any consumer.
- app/data.js: the same payload assigned to window.MINERPAY_DATA,
  so the app also works when index.html is opened straight from
  disk, where fetch of a local JSON file is blocked by browsers.

Each subnet gains its traffic light verdict here, from
minerpay.verdict, so the rule lives in exactly one place in code.
Summary counts in the meta block are computed from the rows, never
typed by hand, so the app can only display figures that came from
the pull.

Usage: python -m minerpay.export
"""
import csv
import json
import math
import os

from .verdict import VERDICT_LABELS, traffic_light

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(HERE, "data")
APP_DIR = os.path.join(HERE, "app")
CSV_PATH = os.path.join(DATA_DIR, "subnet_miner_pay.csv")
META_PATH = os.path.join(DATA_DIR, "pull_meta.json")
JSON_PATH = os.path.join(APP_DIR, "data.json")
JS_PATH = os.path.join(APP_DIR, "data.js")


def parse_float(text):
    """CSV cell to float. Empty becomes None, 'inf' becomes
    math.inf."""
    if text is None or text == "":
        return None
    if text == "inf":
        return math.inf
    return float(text)


def parse_bool(text):
    """CSV cell to bool. Empty becomes None."""
    if text is None or text == "":
        return None
    return text == "True"


def parse_int(text):
    if text is None or text == "":
        return None
    return int(text)


def _json_number(value):
    """Floats for JSON: infinity cannot be encoded, so it becomes
    None and the caller adds a separate flag where it matters."""
    if value is None or (isinstance(value, float)
                          and (math.isinf(value) or math.isnan(value))):
        return None
    return value


def row_to_subnet(row):
    burn_pct = parse_float(row["burn_pct"])
    burn_trap = bool(parse_bool(row["burn_trap"]))
    is_root = bool(parse_bool(row["is_root"]))
    n_participating = parse_int(row["n_participating_miners"]) or 0
    median_part = parse_float(row["median_miner_tao_day"])
    median_all = parse_float(row["median_all_miner_uids_tao_day"])
    break_even = parse_float(row["break_even_days"])

    verdict, reason = traffic_light(
        is_root=is_root,
        burn_trap=burn_trap,
        burn_pct=burn_pct or 0.0,
        n_participating=n_participating,
        median_participating=median_part,
        median_all=median_all,
        break_even=break_even,
    )

    return {
        "netuid": parse_int(row["netuid"]),
        "is_root": is_root,
        "burn_pct": burn_pct,
        "burn_trap": burn_trap,
        "emission_enabled": parse_bool(row["emission_enabled"]),
        "tempo_blocks": parse_int(row["tempo_blocks"]),
        "alpha_price_tao": parse_float(row["alpha_price_tao"]),
        "participant_emission_tao_day":
            parse_float(row["participant_emission_tao_day"]),
        "miner_pool_gross_tao_day":
            parse_float(row["miner_pool_gross_tao_day"]),
        "miner_pool_burn_adjusted_tao_day":
            parse_float(row["miner_pool_burn_adjusted_tao_day"]),
        "miner_emission_observed_tao_day":
            parse_float(row["miner_emission_observed_tao_day"]),
        "model_ratio_observed_over_adjusted":
            parse_float(row["model_ratio_observed_over_adjusted"]),
        "n_uids": parse_int(row["n_uids"]),
        "max_uids": parse_int(row["max_uids"]),
        "subnet_full": parse_bool(row["subnet_full"]),
        "n_miner_uids": parse_int(row["n_miner_uids"]),
        "n_participating_miners": n_participating,
        "n_paid_miners": parse_int(row["n_paid_miners"]),
        "median_miner_tao_day": median_part,
        "median_all_miner_uids_tao_day": median_all,
        "median_paid_miner_tao_day":
            parse_float(row["median_paid_miner_tao_day"]),
        "top_quartile_miner_tao_day":
            parse_float(row["top_quartile_miner_tao_day"]),
        "registration_burn_tao":
            parse_float(row["registration_burn_tao"]),
        "break_even_days": _json_number(break_even),
        "break_even_never": bool(break_even is not None
                                 and math.isinf(break_even)),
        "immunity_period_blocks":
            parse_int(row["immunity_period_blocks"]),
        "lowest_nonimmune_miner_tao_day":
            parse_float(row["lowest_nonimmune_miner_tao_day"]),
        "zero_pay": bool(median_all is not None and median_all == 0),
        "verdict": verdict,
        "verdict_label": VERDICT_LABELS[verdict],
        "verdict_reason": reason,
    }


def build_payload(csv_path=CSV_PATH, meta_path=META_PATH):
    with open(meta_path) as fh:
        pull_meta = json.load(fh)
    with open(csv_path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    subnets = [row_to_subnet(r) for r in rows]
    subnets.sort(key=lambda s: s["netuid"])

    counts = {
        "subnets_total": len(subnets),
        "burn_traps": sum(1 for s in subnets if s["burn_trap"]),
        "zero_pay_subnets": sum(1 for s in subnets if s["zero_pay"]),
        "no_participating_subnets":
            sum(1 for s in subnets if s["n_participating_miners"] == 0),
        "verdict_green": sum(1 for s in subnets
                             if s["verdict"] == "green"),
        "verdict_amber": sum(1 for s in subnets
                             if s["verdict"] == "amber"),
        "verdict_red": sum(1 for s in subnets
                           if s["verdict"] == "red"),
    }
    meta = {
        "block_number": pull_meta["block_number"],
        "block_hash": pull_meta["block_hash"],
        "pulled_at_utc": pull_meta["pulled_at_utc"],
        "endpoint": pull_meta["endpoint"],
        "blocks_per_day": pull_meta["blocks_per_day"],
        "owner_cut_fraction": pull_meta["owner_cut_fraction"],
        "counts": counts,
    }
    return {"meta": meta, "subnets": subnets}


def main():
    payload = build_payload()
    os.makedirs(APP_DIR, exist_ok=True)
    with open(JSON_PATH, "w") as fh:
        json.dump(payload, fh, indent=2)
    with open(JS_PATH, "w") as fh:
        fh.write("window.MINERPAY_DATA = ")
        json.dump(payload, fh, indent=2)
        fh.write(";\n")
    c = payload["meta"]["counts"]
    print(f"block {payload['meta']['block_number']}, "
          f"{c['subnets_total']} subnets, {c['burn_traps']} burn "
          f"traps, {c['zero_pay_subnets']} zero pay subnets, "
          f"{c['no_participating_subnets']} with no scored miner")
    print(f"verdicts: {c['verdict_green']} green, "
          f"{c['verdict_amber']} amber, {c['verdict_red']} red")
    print(f"wrote {JSON_PATH}")
    print(f"wrote {JS_PATH}")


if __name__ == "__main__":
    main()
