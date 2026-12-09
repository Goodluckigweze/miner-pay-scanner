"""Traffic light verdict for one subnet, as a pure function.

The rule (also stated once in README.md, and mirrored by the labels
the web app shows):

- "na"    the root network (netuid 0). Its UIDs are validators, not
          miners, so miner pay does not apply.
- "red"   a burn trap (the subnet burns 99 percent or more of the
          miner incentive), or no miner was scored by the validators
          in the last tempo, or the median scored miner earned zero.
          A new miner should not expect to earn here.
- "amber" scored miners do get paid, but the median registered
          miner UID earned zero (most registrations earn nothing),
          or earning back the registration cost at the median scored
          pay takes over a year.
- "green" none of the above: scored miners get paid, the median
          registered miner UID earns something, and break even at
          the median scored pay is a year or less.

Observed pay decides, not the burn model: a subnet is only green or
amber when the chain actually paid its miners last tempo.
"""
import math

GREEN = "green"
AMBER = "amber"
RED = "red"
NA = "na"

VERDICT_LABELS = {
    GREEN: "Pays its miners",
    AMBER: "Pays some, most earn nothing",
    RED: "Do not expect to earn",
    NA: "Root network",
}

LONG_BREAK_EVEN_DAYS = 365.0


def traffic_light(is_root, burn_trap, burn_pct, n_participating,
                  median_participating, median_all, break_even):
    """Return (verdict, reason) for one subnet row.

    is_root: True for netuid 0.
    burn_trap: True when the burn fraction is at or above 0.99.
    burn_pct: burn percentage, used only in the reason text.
    n_participating: miner UIDs with incentive above zero last tempo.
    median_participating: median daily TAO of participating miners,
        or None when there are none.
    median_all: median daily TAO over every registered miner UID,
        or None when there are no miner UIDs.
    break_even: days to earn back the registration cost at the
        median participating pay; math.inf when that pay is zero,
        None when there is no participating median.
    """
    if is_root:
        return NA, ("Root network. Its UIDs are validators rather "
                    "than miners, so miner pay does not apply here.")
    if burn_trap:
        return RED, (f"Burn trap: this subnet burns {burn_pct:.2f} "
                     "percent of the miner incentive before miners "
                     "are paid.")
    if not n_participating:
        return RED, ("No miner was scored by the validators in the "
                     "last tempo, so no miner was paid.")
    if median_participating is None or median_participating <= 0:
        return RED, ("The median scored miner earned 0 TAO in the "
                     "last tempo.")
    if median_all is not None and median_all <= 0:
        return AMBER, ("Scored miners get paid here, but the median "
                       "registered miner UID earned 0 TAO. Most "
                       "registrations on this subnet earn nothing.")
    if break_even is not None and (math.isinf(break_even)
                                   or break_even > LONG_BREAK_EVEN_DAYS):
        return AMBER, ("Scored miners get paid, but at the median "
                       "scored pay it takes over a year to earn back "
                       "the registration cost.")
    return GREEN, ("Scored miners get paid, the median registered "
                   "miner UID earns something, and break even at "
                   "the median scored pay is a year or less.")
