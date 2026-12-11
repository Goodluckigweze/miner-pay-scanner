"""Read only chain access for the Miner Pay Scanner.

All queries are plain storage reads against the finney endpoint at one
pinned block hash, so every subnet is read from the same chain state.
No wallet, no keys, no signing, no extrinsics.

Storage items used (pallet SubtensorModule unless noted):
  NetworksAdded            map netuid -> bool, the live subnet list
  MinerBurned              map netuid -> I32F32 fixed point fraction
  Burn                     map netuid -> u64 rao, current registration burn
  Tempo                    map netuid -> u16 blocks per tempo
  ImmunityPeriod           map netuid -> u16 blocks of pruning immunity
  MaxAllowedUids           map netuid -> u16 UID capacity
  SubnetworkN              map netuid -> u16 current UID count
  SubnetEmissionEnabled    map netuid -> bool
  SubnetAlphaOutEmission   map netuid -> u64 rao of alpha paid out per block
  SubnetMovingPrice        map netuid -> I32F32 TAO per alpha (EMA price)
  Incentive                map netuid -> Vec<u16> Yuma incentive per UID
  ValidatorPermit          map netuid -> Vec<bool> validator flag per UID
  Active                   map netuid -> Vec<bool> active flag per UID
  Emission                 map netuid -> Vec<u64> rao of alpha (TAO on
                           netuid 0) actually paid per UID in the last
                           completed tempo
  BlockAtRegistration      map (netuid, uid) -> u32 registration block
                           (read for full subnets only: pruning can
                           only bite at capacity)
  SubnetOwnerCut           plain u16, global owner share of emission
  TotalNetworks            plain u16
  SubnetLimit              plain u16 subnet cap
  Timestamp.Now            (pallet Timestamp) head and head-300, used to
                           measure the real block time

Reads use one query_multi call per subnet for the per subnet items,
plus a query_map read of BlockAtRegistration for full subnets.
"""
from dataclasses import dataclass, field

from substrateinterface import SubstrateInterface

from .paymath import RAO_PER_TAO, fixed_i32f32, u16_fraction

FINNEY_URL = "wss://entrypoint-finney.opentensor.ai:443"
PALLET = "SubtensorModule"

PER_NETUID_ITEMS = [
    "MinerBurned", "Burn", "Tempo", "ImmunityPeriod", "MaxAllowedUids",
    "SubnetworkN", "SubnetEmissionEnabled", "SubnetAlphaOutEmission",
    "SubnetMovingPrice", "Incentive", "ValidatorPermit", "Active",
    "Emission",
]


@dataclass
class SubnetRaw:
    netuid: int
    burn_fraction: float
    registration_burn_tao: float
    tempo_blocks: int
    immunity_period_blocks: int
    max_uids: int
    n_uids: int
    emission_enabled: bool
    alpha_out_per_block: float
    price_tao_per_alpha: float
    incentive: list = field(default_factory=list)
    validator_permit: list = field(default_factory=list)
    active: list = field(default_factory=list)
    emission_rao: list = field(default_factory=list)
    registration_blocks: dict = field(default_factory=dict)


@dataclass
class ChainSnapshot:
    block_number: int
    block_hash: str
    timestamp_ms: int
    seconds_per_block: float
    owner_cut_fraction: float
    total_networks: int
    subnet_limit: int
    subnets: list = field(default_factory=list)

    @property
    def blocks_per_day(self):
        return 86400.0 / self.seconds_per_block


def connect(url=FINNEY_URL):
    return SubstrateInterface(url=url)


def _value(result):
    return result.value if hasattr(result, "value") else result


def head_info(sub):
    """Pin the current head block and measure the block time from the
    Timestamp pallet over 300 blocks (the public endpoint prunes older
    state, so the gap is kept short)."""
    head = sub.get_block_number(None)
    block_hash = sub.get_block_hash(head)
    t_now = _value(sub.query("Timestamp", "Now", [], block_hash=block_hash))
    # The public endpoint prunes older state and the pruning window
    # moves, so walk the gap down until a readable old block answers.
    # Nominal Bittensor block time is 12 seconds; that fallback only
    # fires if even a 25 block gap is already discarded.
    seconds_per_block = 12.0
    for gap in (300, 100, 25):
        try:
            old_hash = sub.get_block_hash(head - gap)
            t_old = _value(sub.query("Timestamp", "Now", [],
                                     block_hash=old_hash))
        except Exception:
            continue
        seconds_per_block = (t_now - t_old) / 1000.0 / gap
        break
    return {
        "block_number": head,
        "block_hash": block_hash,
        "timestamp_ms": int(t_now),
        "seconds_per_block": seconds_per_block,
    }


def list_netuids(sub, block_hash):
    return sorted(
        int(key.value[-1]) if isinstance(key.value, (list, tuple))
        else int(key.value)
        for key, added in sub.query_map(PALLET, "NetworksAdded",
                                        block_hash=block_hash)
        if _value(added)
    )


def pull_one(sub, block_hash, netuid):
    """Read one subnet at block_hash. The 13 per subnet items go in a
    single query_multi call. Registration blocks come from query_map
    and are read for full subnets only (pruning can only bite at
    capacity). Building storage keys for hundreds of registration
    entries with create_storage_key was measured to be far slower than
    the map read, so it is not used for them."""
    keys = [sub.create_storage_key(PALLET, item, [netuid])
            for item in PER_NETUID_ITEMS]
    raw = {}
    for skey, sval in sub.query_multi(keys, block_hash=block_hash):
        if sval is not None:
            raw[skey.storage_function] = _value(sval)
    for item in PER_NETUID_ITEMS:
        if item not in raw:
            raw[item] = _value(sub.query(PALLET, item, [netuid],
                                         block_hash=block_hash))

    n_uids = int(raw["SubnetworkN"])
    max_uids = int(raw["MaxAllowedUids"])
    reg_blocks = {}
    if n_uids >= max_uids:
        for key, val in sub.query_map(PALLET, "BlockAtRegistration",
                                      params=[netuid],
                                      block_hash=block_hash):
            kv = key.value
            uid = int(kv[-1]) if isinstance(kv, (list, tuple)) else int(kv)
            reg_blocks[uid] = int(_value(val))

    price = fixed_i32f32(raw["SubnetMovingPrice"]["bits"])
    if netuid == 0:
        # The root network has no alpha token; its Emission vector
        # is already denominated in TAO.
        price = 1.0
    return SubnetRaw(
        netuid=netuid,
        burn_fraction=fixed_i32f32(raw["MinerBurned"]["bits"]),
        registration_burn_tao=int(raw["Burn"]) / RAO_PER_TAO,
        tempo_blocks=int(raw["Tempo"]),
        immunity_period_blocks=int(raw["ImmunityPeriod"]),
        max_uids=max_uids,
        n_uids=n_uids,
        emission_enabled=bool(raw["SubnetEmissionEnabled"]),
        alpha_out_per_block=int(raw["SubnetAlphaOutEmission"])
        / RAO_PER_TAO,
        price_tao_per_alpha=price,
        incentive=[int(x) for x in raw["Incentive"]],
        validator_permit=[bool(x) for x in raw["ValidatorPermit"]],
        active=[bool(x) for x in raw["Active"]],
        emission_rao=[int(x) for x in raw["Emission"]],
        registration_blocks=reg_blocks,
    )


def pull_subnets(sub, block_hash, netuids, head_block, on_subnet=None):
    """Read the given netuids at block_hash, one at a time. If
    on_subnet is given it is called with each SubnetRaw as it lands,
    so callers can persist rows incrementally."""
    subnets = []
    for netuid in netuids:
        # The public endpoint drops requests under load. Retry the
        # same subnet on a fresh connection before giving up, so one
        # timeout does not kill the whole refresh.
        last_error = None
        for attempt in range(4):
            try:
                s = pull_one(sub, block_hash, netuid)
                break
            except Exception as exc:
                last_error = exc
                if attempt == 3:
                    raise
                sub = connect()
        subnets.append(s)
        if on_subnet is not None:
            on_subnet(s)
    return subnets


def pull_snapshot(sub):
    """Read every subnet at the current head block."""
    info = head_info(sub)
    block_hash = info["block_hash"]

    def q(item, params):
        return _value(sub.query(PALLET, item, params,
                                block_hash=block_hash))

    netuids = list_netuids(sub, block_hash)
    subnets = pull_subnets(sub, block_hash, netuids,
                           info["block_number"])
    return ChainSnapshot(
        block_number=info["block_number"],
        block_hash=block_hash,
        timestamp_ms=info["timestamp_ms"],
        seconds_per_block=info["seconds_per_block"],
        owner_cut_fraction=u16_fraction(q("SubnetOwnerCut", [])),
        total_networks=int(q("TotalNetworks", [])),
        subnet_limit=int(q("SubnetLimit", [])),
        subnets=subnets,
    )
