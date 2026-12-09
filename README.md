# Miner Pay Scanner

Live demo: https://goodluckigweze.github.io/miner-pay-scanner/
Repository: https://github.com/Goodluckigweze/miner-pay-scanner

What a Bittensor miner actually earns, subnet by subnet, read from
the chain before you pay to register.

Built for the 2026 Bittensor Global Hackathon, Developer Tools and
Infrastructure track.

## The problem

To mine on a Bittensor subnet you first register a miner slot, and
registration is not free. It burns real TAO, paid once, priced by
demand on that subnet. At the snapshot shipped with this project the
price ran from 0.0005 TAO on the cheapest subnet to about 1.5 TAO on
the most expensive one.

What you get for that money is not obvious, and the honest answer is
usually nothing. We read every subnet on the live finney network at
block 9,686,876 (9 December 2026, 20:05 UTC) and counted what miners
were actually paid in the last completed round of payments:

- On 113 of 137 subnets, the median registered miner slot earned
  exactly 0 TAO. Most people who paid to register are earning
  nothing.
- On 42 subnets, no miner was scored by the validators at all last
  round, so no miner was paid anything.
- 18 subnets are burn traps: the owner has set the subnet to burn 99
  percent or more of the miner incentive before miners are paid. 17
  of them sit at exactly 100 percent.

The burn trap figure deserves a note. Reporting in April 2026
(FalconX, citing taostats) put 67 of 128 subnets at 99 percent burn
or more. We rechecked against the live chain and the count is now 18
of 137. The trap changed shape rather than disappearing: the bigger
risk today is not the burn setting, it is landing on a subnet where
the typical registered miner earns zero. Existing tools rank subnets
for stakers and token holders. Nothing showed a prospective miner
the one number he needs: what a miner here actually takes home.

## What the tool does

The scanner pulls the payment record of every subnet from the chain
and turns it into a table a miner can act on:

- A sortable, searchable table of all subnets with the burn setting,
  the observed median miner pay per day, the top quartile pay, the
  registration cost in TAO, the days to break even at the median pay,
  and a traffic light verdict per subnet.
- A red flag view with the two traps kept separate, because they are
  different traps: the burn traps (99 percent burn or more) and the
  zero pay subnets (median registered miner earned 0 TAO).
- A detail view per subnet with the numbers behind the verdict,
  including how many miner slots are registered, how many were
  scored, and how many were paid, plus the simple pool model next to
  the observed pay so disagreements between the two are visible.
- A how this is calculated section in the app that states the
  formulas and assumptions in plain words.

Observed pay leads. The headline pay figures come from the amounts
the chain actually paid each miner slot last round, never from the
burn model. The burn setting is shown beside them as one factor,
because a setting and a payout record can disagree for a round or
two after an owner changes the setting. Subnet 12 is the extreme
case in this snapshot: its burn reads 99.42 percent, yet its miners
were paid 13.57 TAO in total per day last round, against a burn
adjusted model pool of 0.08 TAO. Subnet 57 reads 100 percent burn
and still paid its one scored miner 12.95 TAO per day. The verdict
follows the observed pay first and flags the burn on top.

## The verdict rule

One rule, stated once, applied by the code in minerpay/verdict.py:

- Green: scored miners were paid, the median registered miner slot
  earned something, and break even at the median scored pay is a
  year or less.
- Amber: scored miners were paid, but the median registered miner
  slot earned nothing, or break even at the median scored pay takes
  over a year.
- Red: a burn trap, or no miner was scored last round, or the median
  scored miner earned zero.
- The root network (subnet 0) is marked separately. Its slots are
  validators, not miners, so miner pay does not apply.

At this snapshot the split is 22 green, 71 amber, 43 red and the
root network. The slowest break evens are subnet 6 at about 810
days, subnet 114 at about 730 days and subnet 75 at about 437 days.
On the 95 subnets that have a scored miner median at all, break even
is under a day on 66 of them, because registration is usually cheap.
The fee is rarely the problem. Earning nothing is.

## How to run

You need Python 3. From the project root:

    python3 -m venv venv
    venv/bin/pip install -r requirements.txt

Refresh the data (a full read only pull of every subnet at one
pinned block, then a rebuild of the app data):

    venv/bin/python refresh.py

Open the app by opening app/index.html in a browser. There is no
build step and nothing to serve; the page reads its data from
app/data.js, which the refresh writes. If you would rather serve
it, any static file server pointed at the app folder works, and the
page then reads app/data.json instead.

Rebuild the app data from the CSV already on disk, without a new
chain pull:

    venv/bin/python refresh.py --export-only

Run the tests (40 of them, covering the maths, the verdict rule and
the export parsing):

    venv/bin/python -m unittest discover -s tests

## Data source

Live chain reads against the public finney endpoint
(wss://entrypoint-finney.opentensor.ai), storage queries only. No
wallet, no keys, no signing, no transactions. Every value in a pull
is read at one pinned block, so the whole table describes the same
moment; the block number and hash are recorded in
data/pull_meta.json next to the full table in
data/subnet_miner_pay.csv.

The short version of the maths, with the full version in the app and
in FEASIBILITY.md: participant emission per day is the chain's per
block alpha payout times the chain's moving average alpha price
times the measured blocks per day. The model miner pool is what is
left after the subnet owner cut (18 percent at this snapshot) split
evenly between miners and validators, then reduced by the burn
setting. Observed pay per miner slot is the amount the chain's
Emission record says that slot was paid last round, converted at
the same price and scaled to a day. Break even is the registration
cost divided by the median scored miner pay, on the stated
assumption that a new miner performs exactly at that median.

## Honest limitations

- This is a snapshot. Burn settings move between blocks (subnet 1
  drifted from 51.98 to 52.25 percent between our two pulls on the
  same day) and payouts change every round. Any count, including the
  trap count, is true of its block and no other.
- Burn and observed pay can disagree, as subnets 12 and 57 show. We
  flag traps on the burn setting and rank on observed pay, and show
  both, but a single snapshot cannot say which one moves next. The
  update rule of the burn setting is not exposed in chain storage.
- TAO figures are converted from alpha at the chain's moving average
  price, not a spot price, so they are approximate to that extent.
- Break even assumes median performance every day. It says nothing
  about the chance of being scored at all, which is the main risk on
  most subnets; that is why the median over all registered slots is
  shown everywhere next to it.
- The pool model can overshoot observed pay where one miner takes
  most of the incentive and the rest is clipped by the scoring
  system (subnet 4 pays 69.4 percent of its model pool for this
  reason). The detail view shows observed pay as a share of the
  model pool so this stays visible.
- Pruning scores are not published on chain. The scanner proxies
  pruning risk with the lowest pay among scored miners past their
  immunity period, read on full subnets only. It is a guide to the
  bar, not a score.
- History is out of reach of the public endpoint, which discards old
  state quickly. Tracking burn or pay over time would need an
  archive node.
- The cost of the hardware, power and bandwidth needed to mine is
  not on chain and is out of scope. A green verdict means the subnet
  pays its miners; it does not mean mining there is profitable for
  you.

## Project layout

- minerpay/pull.py: read only chain access, storage queries at one
  pinned block.
- minerpay/paymath.py: the pure maths (fixed point decoding, burn
  adjustment, break even, median, percentile).
- minerpay/scanner.py: builds the per subnet table (CSV plus pull
  meta) from a pull, in one process or in chunks.
- minerpay/verdict.py: the traffic light rule as a pure function.
- minerpay/export.py: turns the CSV into the app data files and
  computes every summary count from the rows.
- refresh.py: the one command refresh described above.
- app/: the static web app (index.html, styles.css, app.js, and the
  generated data files).
- tests/: unit tests for the maths, the verdict and the export.
- data/: the shipped snapshot (subnet_miner_pay.csv and
  pull_meta.json), plus the first Phase 1 pull kept for audit.
- FEASIBILITY.md: the Phase 1 feasibility note, with the exact chain
  calls, the model checks and the fuller limitations list this
  README summarises.
