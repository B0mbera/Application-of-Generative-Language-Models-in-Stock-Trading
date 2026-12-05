// Shared data-driven pieces for the EN and HU reports. Numbers come straight from outputs/*.json.
// >>> Fill in before submission / Leadás előtt töltsd ki: <<<
#let author-en = "Bence Bombera (Neptun code: PL5SYE)"
#let author-hu = "Bombera Bence (Neptun-kód: PL5SYE)"
#let repo-url = "https://github.com/B0mbera/Application-of-Generative-Language-Models-in-Stock-Trading"
#let repo-link = link(repo-url, raw(repo-url.replace("https://", "")))
#let res = json("/outputs/results.json")
#let sm = json("/outputs/summary.json")
#let exs = json("/outputs/examples.json")
#let chk = json("/outputs/indicator_check.json")
#let val = json("/outputs/validation_report.json")

#let pct(x, d: 1) = if x == none { "–" } else { str(calc.round(x * 100, digits: d)) + "%" }
#let sgn(x, d: 1) = if x == none { "–" } else {
  let v = calc.round(x * 100, digits: d)
  if v == 0 { "±0.0%" } else { (if v > 0 { "+" } else { "" }) + str(v) + "%" }
}
#let short-id(i) = i.replace("EDGAR-8K-0001045810-", "8K-").replace("EDGAR-8K-", "8K-")

#let order = ("buy_and_hold", "long_every_window", "technical_only", "llm_no_text", "llm_masked", "llm_full")

#let results-table(names, heads) = {
  let rows = ()
  for k in order {
    let r = res.at(k)
    rows.push(names.at(k))
    rows.push(sgn(r.total_return))
    rows.push(pct(r.max_drawdown))
    rows.push(if k == "buy_and_hold" { "1" } else { str(r.n_trades) + "/" + str(r.n_decisions) })
    rows.push(if k == "buy_and_hold" { "–" } else { pct(r.hit_rate_gross, d: 0) })
    rows.push(if r.mean_net_per_trade == none { "–" } else { sgn(r.mean_net_per_trade, d: 2) })
  }
  table(
    columns: (auto, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right),
    stroke: 0.4pt + gray, inset: 3pt,
    table.header(..heads.map(h => strong(h))),
    ..rows,
  )
}

#let examples-table(heads, kinds, net: "net") = {
  set par(justify: false)
  let rows = ()
  for e in exs {
    rows.push([#e.date \ #text(size: 6.5pt)[#kinds.at(e.label, default: e.label)]])
    rows.push([#e.action#if e.original_action != none [ (#e.original_action → #text(size: 6.5pt)[#e.veto.replace("_", " ")])]\ conf. #e.confidence])
    rows.push(text(size: 6.8pt)[#e.evidence_ids.map(short-id).join(", ")])
    let r = e.rationale
    rows.push(text(size: 6.8pt)[#if r.len() > 330 { r.slice(0, 330) + "…" } else { r }])
    rows.push([#sgn(e.ret_5d_stock) \ #text(size: 6.5pt)[#net #sgn(e.net_return, d: 2)]])
  }
  table(
    columns: (1.9cm, 3.1cm, 2.6cm, 1fr, 1.6cm),
    align: (left + top, left + top, left + top, left + top, right + top),
    stroke: 0.4pt + gray, inset: 3pt,
    table.header(..heads.map(h => strong(h))),
    ..rows,
  )
}
