"use strict";

/* Miner Pay Scanner front end. Every number rendered here comes
   from the data payload (data.js / data.json) produced by the
   export step. This file contains no figures of its own. */

var VERDICT_RANK = { red: 0, amber: 1, green: 2, na: 3 };

var state = {
  data: null,
  sortKey: "netuid",
  sortDir: 1,
  search: "",
  selected: null
};

function fmtTao(v) {
  if (v === null || v === undefined) return "n/a";
  if (v === 0) return "0";
  if (v >= 100) return v.toFixed(2);
  if (v >= 1) return String(parseFloat(v.toFixed(4)));
  return String(parseFloat(v.toFixed(6)));
}

function fmtPct(v) {
  if (v === null || v === undefined) return "n/a";
  return v.toFixed(2);
}

function fmtDays(s) {
  if (s.break_even_days === null || s.break_even_days === undefined) {
    if (s.break_even_never) return "Never at the median pay";
    return "n/a";
  }
  if (s.break_even_days === 0) return "Under an hour";
  return s.break_even_days.toFixed(1) + " days";
}

function fmtDate(iso) {
  return iso.replace("T", " ").replace("+00:00", " UTC");
}

function el(tag, cls, text) {
  var e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function sortValue(s, key) {
  if (key === "verdict") return VERDICT_RANK[s.verdict];
  if (key === "break_even_days") {
    if (s.break_even_days === null || s.break_even_days === undefined) {
      return Infinity;
    }
    return s.break_even_days;
  }
  return s[key];
}

function compare(a, b, key, dir) {
  var va = sortValue(a, key);
  var vb = sortValue(b, key);
  if (va === null || va === undefined) return 1;
  if (vb === null || vb === undefined) return -1;
  if (va < vb) return -1 * dir;
  if (va > vb) return 1 * dir;
  return a.netuid - b.netuid;
}

function visibleSubnets() {
  var q = state.search.trim();
  var rows = state.data.subnets.filter(function (s) {
    return q === "" || String(s.netuid).indexOf(q) !== -1;
  });
  rows.sort(function (a, b) {
    return compare(a, b, state.sortKey, state.sortDir);
  });
  return rows;
}

function fmtBlock(n) {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

function fmtStamp(iso) {
  var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul",
    "Aug", "Sep", "Oct", "Nov", "Dec"];
  var d = new Date(iso);
  if (isNaN(d.getTime())) return fmtDate(iso);
  var hh = String(d.getUTCHours());
  var mm = String(d.getUTCMinutes());
  if (hh.length < 2) hh = "0" + hh;
  if (mm.length < 2) mm = "0" + mm;
  return d.getUTCDate() + " " + months[d.getUTCMonth()] + " " +
    d.getUTCFullYear() + ", " + hh + ":" + mm + " UTC";
}

function renderSnapshot() {
  var m = state.data.meta;
  document.getElementById("snapshot").textContent =
    "Live chain data · snapshot block " + fmtBlock(m.block_number) +
    " · " + fmtStamp(m.pulled_at_utc) + " · refreshes every 6 hours";
  document.getElementById("how-block").textContent = m.block_number;
  document.getElementById("how-bpd").textContent =
    Math.round(m.blocks_per_day) + " blocks per day, as measured at the pull";
  document.getElementById("how-cut").textContent =
    (m.owner_cut_fraction * 100).toFixed(1) + " percent, as read at the pull";
}

function renderSummary() {
  var c = state.data.meta.counts;
  var cards = [
    [c.subnets_total, "subnets scanned at the snapshot block"],
    [c.burn_traps, "burn traps, at 99 percent burn or more"],
    [c.zero_pay_subnets, "subnets where the median registered miner earned 0 TAO"],
    [c.no_participating_subnets, "subnets where no miner was scored last round"]
  ];
  var wrap = document.getElementById("summary");
  wrap.innerHTML = "";
  cards.forEach(function (pair) {
    var card = el("div", "card");
    card.appendChild(el("span", "num", String(pair[0])));
    card.appendChild(el("span", "cap", pair[1]));
    wrap.appendChild(card);
  });
}

function renderTable() {
  var tbody = document.getElementById("tbody");
  tbody.innerHTML = "";
  visibleSubnets().forEach(function (s) {
    var tr = el("tr");
    if (state.selected === s.netuid) tr.className = "selected";
    tr.appendChild(el("td", null, "Subnet " + s.netuid));
    var vcell = el("td");
    var dot = el("span", "dot " + s.verdict);
    vcell.appendChild(dot);
    vcell.appendChild(document.createTextNode(s.verdict_label));
    tr.appendChild(vcell);
    tr.appendChild(el("td", null, fmtPct(s.burn_pct)));
    tr.appendChild(el("td", null, fmtTao(s.median_miner_tao_day)));
    tr.appendChild(el("td", null, fmtTao(s.top_quartile_miner_tao_day)));
    tr.appendChild(el("td", null, fmtTao(s.registration_burn_tao)));
    tr.appendChild(el("td", null, fmtDays(s)));
    tr.appendChild(el("td", null,
      s.n_paid_miners + " / " + s.n_miner_uids));
    tr.addEventListener("click", function () { selectSubnet(s.netuid); });
    tbody.appendChild(tr);
  });
  document.querySelectorAll("thead th").forEach(function (th) {
    var key = th.getAttribute("data-key");
    var arrow = th.querySelector(".arrow");
    if (arrow) arrow.remove();
    if (key === state.sortKey) {
      th.appendChild(el("span", "arrow",
        state.sortDir === 1 ? " \u25B2" : " \u25BC"));
    }
  });
}

function flagChip(s, text) {
  var chip = el("button", "flag-chip");
  chip.type = "button";
  if (state.selected === s.netuid) chip.classList.add("selected");
  var dot = el("span", "dot " + s.verdict);
  chip.appendChild(dot);
  chip.appendChild(document.createTextNode(text));
  chip.addEventListener("click", function () { selectSubnet(s.netuid); });
  return chip;
}

function renderFlags() {
  var traps = document.getElementById("trap-list");
  var zeros = document.getElementById("zero-list");
  traps.innerHTML = "";
  zeros.innerHTML = "";
  state.data.subnets.forEach(function (s) {
    if (s.burn_trap) {
      traps.appendChild(flagChip(s,
        "Subnet " + s.netuid + ", burns " + fmtPct(s.burn_pct) +
        " percent of the miner incentive"));
    }
    if (s.zero_pay) {
      zeros.appendChild(flagChip(s,
        "Subnet " + s.netuid + ", " + s.n_miner_uids +
        " miner slots registered, " + s.n_paid_miners +
        " paid last round"));
    }
  });
}

function detailRow(k, v) {
  var row = el("div", "row");
  row.appendChild(el("span", "k", k));
  row.appendChild(el("span", "v", v));
  return row;
}

function selectSubnet(netuid) {
  state.selected = netuid;
  var s = null;
  state.data.subnets.forEach(function (x) {
    if (x.netuid === netuid) s = x;
  });
  if (!s) return;
  var section = document.getElementById("detail");
  section.innerHTML = "";
  section.hidden = false;

  section.appendChild(el("h2", null, "Subnet " + s.netuid));
  var banner = el("div", "verdict-banner " + s.verdict);
  var dot = el("span", "dot " + s.verdict);
  banner.appendChild(dot);
  banner.appendChild(document.createTextNode(s.verdict_label));
  banner.appendChild(el("span", "reason", s.verdict_reason));
  section.appendChild(banner);

  var ratio = (s.model_ratio_observed_over_adjusted === null ||
               s.model_ratio_observed_over_adjusted === undefined)
    ? "n/a"
    : (s.model_ratio_observed_over_adjusted * 100).toFixed(1) + " percent";

  var grid = el("div", "detail-grid");
  var rows = [
    ["Burn setting", fmtPct(s.burn_pct) + " percent of the miner incentive" +
      (s.burn_trap ? ", a burn trap" : "")],
    ["Registration cost", fmtTao(s.registration_burn_tao) + " TAO, burned once"],
    ["Break even at median scored pay", fmtDays(s)],
    ["Median scored miner pay", fmtTao(s.median_miner_tao_day) + " TAO per day"],
    ["Median paid miner pay", fmtTao(s.median_paid_miner_tao_day) + " TAO per day"],
    ["Median over all registered miner slots",
      fmtTao(s.median_all_miner_uids_tao_day) + " TAO per day"],
    ["Top quartile scored miner pay",
      fmtTao(s.top_quartile_miner_tao_day) + " TAO per day"],
    ["Total paid to miners, per day rate",
      fmtTao(s.miner_emission_observed_tao_day) + " TAO per day"],
    ["Miner pool before burn, model",
      fmtTao(s.miner_pool_gross_tao_day) + " TAO per day"],
    ["Miner pool after burn, model",
      fmtTao(s.miner_pool_burn_adjusted_tao_day) + " TAO per day"],
    ["Observed pay as a share of the model pool", ratio],
    ["All participant emission, per day",
      fmtTao(s.participant_emission_tao_day) + " TAO per day"],
    ["Alpha price used", fmtTao(s.alpha_price_tao) + " TAO per alpha"],
    ["Miner slots registered", String(s.n_miner_uids)],
    ["Scored last round", String(s.n_participating_miners)],
    ["Paid last round", String(s.n_paid_miners)],
    ["Slots on this subnet",
      s.n_uids + " of " + s.max_uids + (s.subnet_full ? ", full" : "")],
    ["Emission switched on", s.emission_enabled ? "Yes" : "No"],
    ["Tempo length", s.tempo_blocks + " blocks"],
    ["Pruning immunity period", s.immunity_period_blocks + " blocks"],
    ["Lowest pay among scored miners past immunity",
      s.lowest_nonimmune_miner_tao_day === null ||
      s.lowest_nonimmune_miner_tao_day === undefined
        ? "n/a, read on full subnets only"
        : fmtTao(s.lowest_nonimmune_miner_tao_day) + " TAO per day"]
  ];
  rows.forEach(function (pair) {
    grid.appendChild(detailRow(pair[0], pair[1]));
  });
  section.appendChild(grid);
  renderTable();
  renderFlags();
  section.scrollIntoView({ behavior: "smooth", block: "start" });
}

function setView(flags) {
  document.getElementById("view-all").hidden = flags;
  document.getElementById("view-flags").hidden = !flags;
  document.getElementById("btn-all").classList.toggle("active", !flags);
  document.getElementById("btn-flags").classList.toggle("active", flags);
}

function start(data) {
  state.data = data;
  renderSnapshot();
  renderSummary();
  renderTable();
  renderFlags();
  document.querySelectorAll("thead th").forEach(function (th) {
    th.addEventListener("click", function () {
      var key = th.getAttribute("data-key");
      if (state.sortKey === key) {
        state.sortDir = -state.sortDir;
      } else {
        state.sortKey = key;
        state.sortDir = 1;
      }
      renderTable();
    });
  });
  document.getElementById("search").addEventListener("input", function (e) {
    state.search = e.target.value;
    renderTable();
  });
  document.getElementById("btn-all").addEventListener("click", function () {
    setView(false);
  });
  document.getElementById("btn-flags").addEventListener("click", function () {
    setView(true);
  });
}

if (window.MINERPAY_DATA) {
  start(window.MINERPAY_DATA);
} else {
  fetch("data.json")
    .then(function (r) { return r.json(); })
    .then(start)
    .catch(function () {
      document.getElementById("snapshot").textContent =
        "The snapshot data could not be loaded. Run the refresh command " +
        "to regenerate it.";
    });
}
