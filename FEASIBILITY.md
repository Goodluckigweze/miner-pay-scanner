# Miner Pay Scanner: Phase 1 feasibility note

Date of pull: 9 December 2026
Verdict: the data is available on chain, the pull works, and the
scanner core is built and tested. Details and caveats below. Nothing
in this note is estimated silently; anything the chain does not
expose is labelled as such.

## What was built

- minerpay/pull.py: read only chain access. No wallet, no keys, no
  signing, no extrinsics. Storage reads only.
- minerpay/paymath.py: pure maths functions (fixed point decoding,
  burn adjustment, break even, median, percentile).
- minerpay/scanner.py: builds the per subnet table. Runs as a full
  pull in one process, or in chunks pinned to one block, then a
  finalize step that writes the CSV.
- tests/test_paymath.py: 22 unit tests for the maths. All 22 pass
  (python -m unittest discover -s tests).
- data/subnet_miner_pay.csv: the full computed table, 137 subnets,
  28 columns.
- data/pull_meta.json: block, timestamp and settings of the pull.
- data/pull_block_9686561.csv and its meta file: the first complete
  pull, kept for audit. It agrees with the main pull on the headline
  count (see the sanity check).

Environment: Python venv inside the project folder. bittensor
11.3.8 (the official SDK) and substrate-interface 1.9.0 installed
from requirements.txt. The read path uses substrate-interface
storage queries directly, which is the same layer the SDK wraps.

## Data source and exact chain calls

Endpoint: wss://entrypoint-finney.opentensor.ai:443 (finney
mainnet, read only).

All values in the main pull were read at one pinned block:
block 9,686,708, block timestamp 2026-12-09T19:31:48 UTC. The
block hash is recorded in data/pull_meta.json. Pinning matters
because the values move; a pull that reads each subnet at a
different head would mix chain states.

Storage items read, all in pallet SubtensorModule unless noted:

- NetworksAdded: the live subnet list (137 netuids, 0 to 136).
- MinerBurned: per subnet burn fraction. Stored as I32F32 fixed
  point, decoded as bits divided by 2^32.
- Burn: per subnet registration burn cost, u64 rao, divided by
  1e9 to get TAO.
- Tempo: blocks per tempo, per subnet.
- ImmunityPeriod: blocks of pruning immunity after registration.
- MaxAllowedUids and SubnetworkN: subnet capacity and current
  UID count.
- SubnetEmissionEnabled: whether the subnet pays emission.
- SubnetAlphaOutEmission: alpha paid to participants per block,
  u64 rao.
- SubnetMovingPrice: TAO per alpha, I32F32, same decoding as
  MinerBurned.
- Incentive: Vec of u16 per UID, the Yuma incentive scores.
- ValidatorPermit: Vec of bool per UID. A UID without a permit is
  counted as a miner UID.
- Emission: Vec of u64 per UID, the amount actually paid to each
  UID in the last completed tempo, in alpha (in TAO on netuid 0).
- BlockAtRegistration: registration block per UID, read only for
  full subnets, because pruning can only bite at capacity.
- SubnetOwnerCut: global u16, read as 11796 of 65535, which is
  0.18 (18 percent).
- TotalNetworks: 137. SubnetLimit: 160.
- Timestamp.Now (pallet Timestamp): head and head minus 300
  blocks, used to measure the real block time: exactly 12.0
  seconds, so 7200 blocks per day.

## Formulas and assumptions

Stated plainly, in the order the scanner applies them:

1. Participant emission per day in TAO equals SubnetAlphaOutEmission
   times SubnetMovingPrice times blocks per day. Assumption: the
   moving price is the right conversion from alpha to TAO. It is
   the chain's own exponential moving average price, not a spot
   price, so TAO figures are approximate to that extent.
2. Gross miner pool per day equals participant emission times
   (1 minus owner cut) times 0.5. Assumption: after the 18 percent
   owner cut, the participant pool splits evenly between miners
   and validators before burn and before Yuma clipping. This held
   exactly on the subnets checked by hand (see model check).
3. Burn adjusted miner pool equals gross miner pool times
   (1 minus MinerBurned).
4. Observed miner pay per UID per day is read from the Emission
   vector: amount paid last tempo, times price, times tempos per
   day (blocks per day divided by tempo). Observed pay is treated
   as ground truth. It is never multiplied by (1 minus burn)
   again, because whatever the chain did about the burn is already
   inside the paid amounts.
5. Miner populations. A participating miner is a miner UID with
   incentive above zero, meaning the validators actually scored it
   last tempo. The headline median is the median daily pay over
   participating miners. Two contrast columns are included: the
   median over paid miners only, and the median over all miner
   UIDs including idle registrations.
6. Top quartile is the 75th percentile over participating miners.
7. Break even days equals the current registration burn divided
   by the headline median daily pay. Assumption: a new miner who
   performs at the median of participating miners earns that
   median every day. It says nothing about the chance of reaching
   the participating set at all, which the all UID median exposes
   (it is zero on most subnets). Break even is rounded to 0.1
   days in the CSV, so 0.0 means under about an hour.
8. Lowest nonimmune miner pay is the smallest daily pay among
   participating miners whose registration block is at least
   ImmunityPeriod blocks old, on full subnets. It is a pruning
   risk proxy, not a pruning score (see what the chain does not
   expose).

## Sanity check: burn traps versus the published figure

Published figure: 67 of 128 subnets burning 99 percent or more of
miner incentives (FalconX citing taostats, April 2026).

Live pull at block 9,686,708: 18 of 137 subnets at 99 percent burn
or above. 17 sit at exactly 100 percent. Subnet 12 sits at 99.42
percent. The next highest subnets are 98.03 and 98.01 percent, so
the count is not sitting on a knife edge at the threshold.

Corroboration: an independent complete pull at block 9,686,561
(the archived CSV) also counted 18, and a direct MinerBurned map
read at block 9,686,701 also counted 18.

Disclosure: one earlier scanner run reported 24 traps and no
model outliers. Its output files never persisted separately from
the run above, and the figure could not be reconciled against
the two verifiable pulls, so it is recorded here but not used.

Why the count fell from 67 of 128 to 18 of 137 (reasoning, not
verified line by line): the subnet count grew from 128 to 137
and the cap is now 160, so the denominator changed. Reporting
from mid 2026 describes an emissions halt that hit high burn
subnets in June 2026 and a MinerBurned penalty added by spec 431
in July 2026, both of which pushed owners to lower burn settings.
MinerBurned also moves over time: subnet 1 drifted from 0.5212
to 0.5198 over 50 blocks during this session. Any trap count is
a snapshot, not a constant.

## Model check: where the simple model and the chain disagree

The scanner prints the burn adjusted model pool and the observed
miner pay side by side, plus their ratio, so disagreement is
visible instead of hidden.

- Subnet 1: ratio 1.000. Model and observed match on the total,
  and the per UID payout identity (incentive share times pool)
  matched to three decimals.
- Subnet 4: ratio 0.694, fully explained. Its miners hold only
  69.4 percent of the incentive range (one dominant miner, the
  rest clipped by Yuma), and the unclaimed share went to
  validators. Observed below model here means clipping, not burn.
- 11 subnets show observed pay above the burn adjusted model by
  more than 1 percent: 12, 23, 24, 37, 42, 43, 44, 58, 116, 120,
  135. Subnet 12 is the extreme case: burn reads 99.42 percent,
  yet its miners received essentially the full pre burn pool last
  tempo (observed 13.57 TAO per day against a burn adjusted
  model of 0.08).
- Subnet 57 reads 100 percent burn and still paid its one
  participating miner 12.93 TAO per day last tempo.

Interpretation, labelled as such: the Emission vector is the last
completed tempo, while MinerBurned is a current value that moves
between blocks. On a minority of subnets the two are not in
lockstep, most plausibly because the burn value changed after
that tempo paid out. The exact update rule of MinerBurned is not
exposed in the storage metadata (see below), so this cannot be
settled from a single snapshot. What would settle it: tracking
MinerBurned and Emission across several tempos on the flagged
subnets. For the product, the safe design is the one already in
the CSV: show the burn figure and the observed pay together, and
flag traps on the burn figure while letting users see if miners
were in fact paid last tempo.

## Headline findings from the pull

- 18 of 137 subnets are burn traps at the 99 percent line.
- 113 of 137 subnets have a median miner UID pay of exactly zero
  when every registered miner UID is counted. Most registered
  miner UIDs earn nothing.
- 42 subnets had no participating miner at all last tempo (no
  miner UID with incentive above zero). That list includes 16 of
  the 17 subnets at 100 percent burn.
- 95 subnets have a participating miner median. On 65 of those,
  break even is under a day, because registration is cheap:
  0.0005 TAO minimum, 1.17 TAO maximum across all subnets.
- The slowest break evens are subnet 6 at 810 days, subnet 114
  at 733 days and subnet 75 at 438 days.
- Conclusion for the product: for a prospective miner the real
  risk is not the registration fee and not only the burn. It is
  landing on a subnet where the typical UID earns nothing at
  all. The scanner should rank by observed pay and participation
  first, with the burn trap flag on top.

## What the chain does not expose

Labelled plainly, per field:

- Pruning scores: there is no PruningScores storage item in
  this runtime (only NullPruningTarget and ValidatorPruneLen).
  Per UID pruning scores cannot be read. The scanner proxies
  pruning risk with the lowest nonimmune participating miner
  pay, the immunity period and whether the subnet is full.
- The Active vector: it exists, but it does not mark miners.
  Checked directly: on subnet 4 zero miner UIDs carry Active
  true, yet one miner was paid; on subnet 1 the top paid miner
  carries Active false. It is not used as a participation
  signal. Participation is read from Incentive instead.
- The update rule of MinerBurned: storage holds the current
  value only. That it moves between blocks was measured (subnet
  1 above), and that it can disagree with the last tempo of
  payouts was measured (subnets 12 and 57 above). Why it moves
  is not readable from chain state alone.
- History: the public endpoint prunes state quickly. Reads at
  head minus 300 blocks failed intermittently with state
  discarded during this session. This pull is one block
  snapshot. Burn or payout history would need an archive node.
- Off chain costs: hardware, power and bandwidth costs of
  mining, and any alpha price movement after the pull, are not
  on chain and are out of scope for this phase.

## How to run

- Full pull: python -m minerpay.scanner
- Chunked pull at one pinned block: python -m minerpay.scanner
  with the chunk arguments, then python -m minerpay.scanner
  with the finalize flag.
- Tests: python -m unittest discover -s tests
