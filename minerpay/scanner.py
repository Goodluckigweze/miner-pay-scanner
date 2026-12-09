"""Miner Pay Scanner: build the per subnet miner pay table.

Usage:
  python -m minerpay.scanner                 full pull in one process
  python -m minerpay.scanner --chunk A B     pull netuids A..B at the
                                             block pinned in
                                             data/pull_head.json
                                             (created by the first
                                             chunk) and append rows to
                                             data/rows.jsonl
  python -m minerpay.scanner --finalize      build the CSV and meta
                                             files from rows.jsonl

Model (all assumptions also stated in FEASIBILITY.md):
- Blocks per day come from the measured block time (12.0 s on finney at
  pull time, so 7200 blocks per day).
- Participant emission per day = SubnetAlphaOutEmission (alpha paid to
  participants per block) x price (SubnetMovingPrice, TAO per alpha)
  x blocks per day.
- The nominal miner pool is half of the participant emission left
  after the global owner cut (SubnetOwnerCut, 18 percent at pull
  time): pool = participant x (1 - owner cut) x 0.5. Verified against
  the chain's own payout vector on sampled subnets.
- Burn adjusted miner pool = nominal pool x (1 - MinerBurned).
- Per UID daily pay is read from the chain's Emission vector, the
  amount actually paid per UID in the last completed tempo, scaled by
  price and tempos per day. Observed pay already reflects whatever
  the chain did with the burn, so it is never multiplied by
  (1 - burn) again.
- Miner populations: a miner UID has no validator permit. A
  participating miner has incentive above zero, meaning the
  validators actually scored it last tempo. The headline median is
  over participating miners. The median over all miner UIDs
  (including idle registrations that earned nothing) and the median
  over paid miners are included for contrast. The chain's Active
  vector is not used: checked on sampled subnets, it does not mark
  miners (the top paid miners carry Active = False).
- Break even days = current registration burn / headline median daily
  pay. Infinite when the median participating miner earns zero.
"""
import argparse
import csv
import json
import math
import os
from datetime import datetime, timezone

from .paymath import (burn_adjusted_emission, break_even_days,
                      is_burn_trap, median, percentile)
from .pull import (ChainSnapshot, connect, head_info, list_netuids,
                   pull_snapshot, pull_subnets)
from .paymath import u16_fraction

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(HERE, "data")
CSV_PATH = os.path.join(DATA_DIR, "subnet_miner_pay.csv")
META_PATH = os.path.join(DATA_DIR, "pull_meta.json")
HEAD_PATH = os.path.join(DATA_DIR, "pull_head.json")
ROWS_PATH = os.path.join(DATA_DIR, "rows.jsonl")

FIELDS = [
    "netuid", "is_root", "burn_fraction", "burn_pct", "burn_trap",
    "emission_enabled", "tempo_blocks", "tempos_per_day",
    "alpha_price_tao", "participant_emission_tao_day",
    "miner_pool_gross_tao_day", "miner_pool_burn_adjusted_tao_day",
    "miner_emission_observed_tao_day", "model_ratio_observed_over_adjusted",
    "n_uids", "max_uids", "subnet_full", "n_miner_uids",
    "n_participating_miners", "n_paid_miners", "median_miner_tao_day",
    "median_all_miner_uids_tao_day", "median_paid_miner_tao_day",
    "top_quartile_miner_tao_day",
    "registration_burn_tao", "break_even_days",
    "immunity_period_blocks", "lowest_nonimmune_miner_tao_day",
]

STORAGE_ITEMS = [
    "NetworksAdded", "MinerBurned", "Burn", "Tempo", "ImmunityPeriod",
    "MaxAllowedUids", "SubnetworkN", "SubnetEmissionEnabled",
    "SubnetAlphaOutEmission", "SubnetMovingPrice", "Incentive",
    "ValidatorPermit", "Active", "Emission", "BlockAtRegistration",
    "SubnetOwnerCut", "BlockEmission", "TotalNetworks", "SubnetLimit",
    "Timestamp.Now",
]


def subnet_row(snap, s):
    bpd = snap.blocks_per_day
    tempos_per_day = bpd / s.tempo_blocks if s.tempo_blocks else 0.0
    participant = s.alpha_out_per_block * s.price_tao_per_alpha * bpd
    if s.netuid == 0:
        gross = adjusted = None
    else:
        gross = participant * (1.0 - snap.owner_cut_fraction) * 0.5
        adjusted = burn_adjusted_emission(gross, s.burn_fraction)

    n = min(len(s.incentive), len(s.validator_permit), len(s.active),
            len(s.emission_rao))
    per_uid_day = [
        (s.emission_rao[i] / 1e9) * s.price_tao_per_alpha * tempos_per_day
        for i in range(n)
    ]
    miner_uids = [i for i in range(n) if not s.validator_permit[i]]
    participating = [i for i in miner_uids if s.incentive[i] > 0]
    part_pays = [per_uid_day[i] for i in participating]
    all_pays = [per_uid_day[i] for i in miner_uids]
    paid_pays = [p for p in part_pays if p > 0.0]
    observed_total = sum(per_uid_day[i] for i in miner_uids)

    med_part = median(part_pays) if part_pays else None
    med_all = median(all_pays) if all_pays else None
    med_paid = median(paid_pays) if paid_pays else None
    top_q = percentile(part_pays, 75) if part_pays else None
    be = (break_even_days(s.registration_burn_tao, med_part)
          if med_part is not None else None)
    ratio = (observed_total / adjusted
             if adjusted else None)

    nonimmune = []
    for i in participating:
        reg = s.registration_blocks.get(i)
        if reg is None:
            continue
        if snap.block_number - reg >= s.immunity_period_blocks:
            nonimmune.append(per_uid_day[i])
    lowest_nonimmune = min(nonimmune) if nonimmune else None

    def f(x, nd=6):
        return "" if x is None else round(x, nd)

    return {
        "netuid": s.netuid,
        "is_root": s.netuid == 0,
        "burn_fraction": f(s.burn_fraction, 6),
        "burn_pct": f(s.burn_fraction * 100.0, 2),
        "burn_trap": is_burn_trap(s.burn_fraction),
        "emission_enabled": s.emission_enabled,
        "tempo_blocks": s.tempo_blocks,
        "tempos_per_day": f(tempos_per_day, 3),
        "alpha_price_tao": f(s.price_tao_per_alpha, 6),
        "participant_emission_tao_day": f(participant, 4),
        "miner_pool_gross_tao_day": f(gross, 4),
        "miner_pool_burn_adjusted_tao_day": f(adjusted, 4),
        "miner_emission_observed_tao_day": f(observed_total, 4),
        "model_ratio_observed_over_adjusted":
            f(ratio, 3) if ratio is not None else "",
        "n_uids": s.n_uids,
        "max_uids": s.max_uids,
        "subnet_full": s.n_uids >= s.max_uids if s.max_uids else "",
        "n_miner_uids": len(miner_uids),
        "n_participating_miners": len(participating),
        "n_paid_miners": len(paid_pays),
        "median_miner_tao_day": f(med_part),
        "median_all_miner_uids_tao_day": f(med_all),
        "median_paid_miner_tao_day": f(med_paid),
        "top_quartile_miner_tao_day": f(top_q),
        "registration_burn_tao": f(s.registration_burn_tao, 6),
        "break_even_days": ("inf" if be == math.inf else f(be, 1))
        if be is not None else "",
        "immunity_period_blocks": s.immunity_period_blocks,
        "lowest_nonimmune_miner_tao_day": f(lowest_nonimmune),
    }


def _snapshot_shell(head):
    return ChainSnapshot(
        block_number=head["block_number"],
        block_hash=head["block_hash"],
        timestamp_ms=head["timestamp_ms"],
        seconds_per_block=head["seconds_per_block"],
        owner_cut_fraction=head["owner_cut_fraction"],
        total_networks=head["total_networks"],
        subnet_limit=head["subnet_limit"],
        subnets=[],
    )


def run_chunk(lo, hi):
    sub = connect()
    if os.path.exists(HEAD_PATH):
        with open(HEAD_PATH) as fh:
            head = json.load(fh)
    else:
        info = head_info(sub)
        bh = info["block_hash"]

        def q(item):
            r = sub.query("SubtensorModule", item, [], block_hash=bh)
            return r.value if hasattr(r, "value") else r

        head = dict(info)
        head["owner_cut_fraction"] = u16_fraction(q("SubnetOwnerCut"))
        head["total_networks"] = int(q("TotalNetworks"))
        head["subnet_limit"] = int(q("SubnetLimit"))
        head["netuids"] = list_netuids(sub, bh)
        with open(HEAD_PATH, "w") as fh:
            json.dump(head, fh, indent=2)
        print("pinned head:", head["block_number"], bh)

    targets = [n for n in head["netuids"] if lo <= n <= hi]
    snap = _snapshot_shell(head)
    fh = open(ROWS_PATH, "a")

    def append_row(s):
        fh.write(json.dumps(subnet_row(snap, s)) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
        print(f"  netuid {s.netuid} done", flush=True)

    subnets = pull_subnets(sub, head["block_hash"], targets,
                           head["block_number"], on_subnet=append_row)
    fh.close()
    print(f"chunk {lo}..{hi}: appended {len(subnets)} rows "
          f"(netuids {targets[0]}..{targets[-1]})")


def finalize():
    with open(HEAD_PATH) as fh:
        head = json.load(fh)
    by_netuid = {}
    with open(ROWS_PATH) as fh:
        for line in fh:
            row = json.loads(line)
            by_netuid[row["netuid"]] = row
    rows = [by_netuid[n] for n in sorted(by_netuid)]

    with open(CSV_PATH, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    traps_all = [r for r in rows if r["burn_trap"]]
    traps_no_root = [r for r in traps_all if not r["is_root"]]
    over = [r["netuid"] for r in rows
            if r["model_ratio_observed_over_adjusted"] not in ("", None)
            and float(r["model_ratio_observed_over_adjusted"]) > 1.01]

    meta = {
        "block_number": head["block_number"],
        "block_hash": head["block_hash"],
        "pulled_at_utc": datetime.fromtimestamp(
            head["timestamp_ms"] / 1000.0, tz=timezone.utc).isoformat(),
        "seconds_per_block_measured": head["seconds_per_block"],
        "blocks_per_day": 86400.0 / head["seconds_per_block"],
        "owner_cut_fraction": head["owner_cut_fraction"],
        "total_networks_storage": head["total_networks"],
        "subnet_limit_storage": head["subnet_limit"],
        "subnets_pulled": len(rows),
        "burn_traps_all": len(traps_all),
        "burn_traps_excluding_root": len(traps_no_root),
        "model_check_subnets_observed_over_adjusted_by_gt_1pct": over,
        "storage_items": STORAGE_ITEMS,
        "endpoint": "wss://entrypoint-finney.opentensor.ai:443",
    }
    with open(META_PATH, "w") as fh:
        json.dump(meta, fh, indent=2)

    print(f"block {head['block_number']} at {meta['pulled_at_utc']}")
    print(f"block time {head['seconds_per_block']:.2f} s, "
          f"{meta['blocks_per_day']:.0f} blocks per day")
    print(f"subnets pulled: {len(rows)} "
          f"(TotalNetworks storage says {head['total_networks']}, "
          f"cap {head['subnet_limit']})")
    print(f"burn traps (>=99% burn): {len(traps_all)} of {len(rows)} "
          f"including root, {len(traps_no_root)} excluding root")
    print("published comparison: 67 of 128 (FalconX citing taostats, "
          "April 2026)")
    print(f"model check: subnets where observed miner pay exceeds the "
          f"burn adjusted model by >1%: {over if over else 'none'}")
    print(f"wrote {CSV_PATH}")
    print(f"wrote {META_PATH}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chunk", nargs=2, type=int, metavar=("A", "B"))
    parser.add_argument("--finalize", action="store_true")
    args = parser.parse_args()
    if args.chunk:
        run_chunk(args.chunk[0], args.chunk[1])
    elif args.finalize:
        finalize()
    else:
        snap = pull_snapshot(connect())
        rows = [subnet_row(snap, s) for s in snap.subnets]
        head = {
            "block_number": snap.block_number,
            "block_hash": snap.block_hash,
            "timestamp_ms": snap.timestamp_ms,
            "seconds_per_block": snap.seconds_per_block,
            "owner_cut_fraction": snap.owner_cut_fraction,
            "total_networks": snap.total_networks,
            "subnet_limit": snap.subnet_limit,
            "netuids": [s.netuid for s in snap.subnets],
        }
        with open(HEAD_PATH, "w") as fh:
            json.dump(head, fh, indent=2)
        with open(ROWS_PATH, "w") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        finalize()


if __name__ == "__main__":
    main()
