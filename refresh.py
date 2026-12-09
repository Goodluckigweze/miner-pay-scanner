"""Refresh the Miner Pay Scanner data and rebuild the app data.

One command:

    venv/bin/python refresh.py

It reruns the Phase 1 pull and then the export step:

1. Any stale pin and row files are removed, so the pull always
   pins a fresh head block.
2. A first small chunk (netuid 0 only) pins that head block in
   data/pull_head.json.
3. Three chunk pulls then run side by side over the subnet ranges
   0 to 45, 46 to 90 and 91 to the top, all reading at the pinned
   block and appending rows to data/rows.jsonl as they land. The
   chunks overlap on netuid 0, which is harmless: the finalize
   step keeps one row per subnet.
4. The finalize step builds data/subnet_miner_pay.csv and
   data/pull_meta.json from the rows.
5. The export step (python -m minerpay.export) regenerates the
   app data files app/data.json and app/data.js.

    venv/bin/python refresh.py --export-only

skips the chain pull and only rebuilds the app data files from the
CSV already on disk.

No wallet, no keys, no signing. The pull is storage reads only,
using the minerpay module unchanged.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
PIN_PATH = os.path.join(DATA_DIR, "pull_head.json")
ROWS_PATH = os.path.join(DATA_DIR, "rows.jsonl")

CHUNKS = [(0, 45), (46, 90), (91, 200)]


def run(cmd, **kwargs):
    print(f"=== {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, **kwargs)


def pull():
    for path in (PIN_PATH, ROWS_PATH):
        if os.path.exists(path):
            os.remove(path)
    pin = run([sys.executable, "-m", "minerpay.scanner",
               "--chunk", "0", "0"])
    if pin.returncode != 0:
        return pin.returncode
    procs = []
    for lo, hi in CHUNKS:
        cmd = [sys.executable, "-m", "minerpay.scanner",
               "--chunk", str(lo), str(hi)]
        print(f"=== {' '.join(cmd)}", flush=True)
        procs.append(subprocess.Popen(cmd))
    for proc in procs:
        proc.wait()
        if proc.returncode != 0:
            return proc.returncode
    fin = run([sys.executable, "-m", "minerpay.scanner", "--finalize"])
    return fin.returncode


def main():
    export_only = "--export-only" in sys.argv[1:]
    if not export_only:
        code = pull()
        if code != 0:
            print(f"refresh stopped: chain pull failed with exit "
                  f"code {code}", file=sys.stderr)
            return code
    exp = run([sys.executable, "-m", "minerpay.export"])
    if exp.returncode != 0:
        print("refresh stopped: export failed", file=sys.stderr)
        return exp.returncode
    print("refresh complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
