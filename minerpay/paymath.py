"""Pure maths for the Miner Pay Scanner. No chain access in here.

Conventions:
- Amounts of TAO are floats in whole TAO (1 TAO = 1e9 rao).
- Fractions are floats in [0, 1] unless stated otherwise.
"""
import math

U16_MAX = 65535.0
RAO_PER_TAO = 1e9
BURN_TRAP_THRESHOLD = 0.99


def fixed_i32f32(bits):
    """Decode a fixed point value stored as its raw bits.

    The subtensor runtime stores MinerBurned and SubnetMovingPrice as
    I32F32 fixed point numbers, which substrate-interface returns as
    {'bits': n}. The value is n / 2**32.
    """
    return bits / float(2 ** 32)


def u16_fraction(value):
    """Convert a u16 fixed point chain value to a fraction of 1."""
    return value / U16_MAX


def burn_adjusted_emission(gross_tao_per_day, burn_fraction):
    """Miner emission left after the subnet burns its share.

    gross_tao_per_day: nominal miner pool per day in TAO.
    burn_fraction: MinerBurned for the subnet, 0 to 1.
    """
    if not 0.0 <= burn_fraction <= 1.0:
        raise ValueError("burn_fraction must be between 0 and 1")
    return gross_tao_per_day * (1.0 - burn_fraction)


def break_even_days(registration_cost_tao, daily_income_tao):
    """Days for a miner earning daily_income_tao to recover the
    one off registration burn. Infinite when the income is zero."""
    if registration_cost_tao < 0 or daily_income_tao < 0:
        raise ValueError("amounts must not be negative")
    if daily_income_tao == 0:
        return math.inf
    return registration_cost_tao / daily_income_tao


def is_burn_trap(burn_fraction):
    """A subnet is a burn trap when it burns 99 percent or more of
    the miner incentive."""
    return burn_fraction >= BURN_TRAP_THRESHOLD


def median(values):
    """Median of a list of numbers. Raises on an empty list."""
    if not values:
        raise ValueError("median of empty list")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def percentile(values, q):
    """q-th percentile (q in [0, 100]) with linear interpolation
    between closest ranks, the same method numpy uses by default."""
    if not values:
        raise ValueError("percentile of empty list")
    if not 0.0 <= q <= 100.0:
        raise ValueError("q must be between 0 and 100")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (q / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[int(rank)])
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight
