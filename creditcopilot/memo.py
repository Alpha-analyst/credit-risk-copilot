"""Credit memo: borrower profile, ratio trends, scorecard breakdown, stress tests, recommendation and covenants."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

from . import scorecard as sc
from .fin import Company, crore, pct, q
from .web import chip, e, page, table

D = Decimal
FOOT = ("Data: Screener.in annual tables (compiled from company filings), prices of 21 Dec 2026. ₹ crore. "
        "An internal-style grade built for learning; not a credit rating and not lending advice. "
        '<a href="https://github.com/Alpha-analyst/credit-risk-copilot">github.com/Alpha-analyst/credit-risk-copilot</a>')
GRADE_KIND = {"CR1": "ok", "CR2": "ok", "CR3": "ok", "CR4": "warn", "CR5": "warn", "CR6": "bad", "CR7": "bad"}


@dataclass
class Memo:
    company: Company
    score: sc.Score
    stress: list[dict]
    levers: list[str]
    decision: str
    reasons: list[str]
    covenants: list[str]
    strengths: list[str]
    risks: list[str]
    trend: list[tuple[int, sc.Score]]
    settings: sc.Settings


def half_floor(v: Decimal) -> Decimal:
    return (v * 2).to_integral_value(rounding=ROUND_FLOOR) / 2


def decide(base: sc.Score, stressed: sc.Score) -> tuple[str, list[str]]:
    """Stated rule: approve on CR1-CR3 if the combined stress keeps cover at 2x or more; decline on CR6-CR7 or stressed cover below 1.5x; else covenants."""
    icr = stressed.ratios["interest_cover"]
    reasons = [f"Base grade {base.grade} ({base.label}), {q(base.points, 1)} of 100 points",
               f"Under EBITDA −20% and rates +2 points: grade {stressed.grade}, interest cover {q(icr, 2)}x"]
    rank = int(base.grade[2])
    if rank >= 6 or icr < D("1.5"):
        return "Decline", reasons
    if rank <= 3 and icr >= 2:
        return "Approve", reasons
    return "Approve with covenants", reasons


def covenants(base: sc.Score, decision: str) -> list[str]:
    if decision == "Decline":
        return ["None proposed: the recommendation is to decline."]
    r = base.ratios
    nd = r["net_debt_ebitda"]
    max_lev = min(max(half_floor(nd) + D("1"), D("1.5")), D("3.5"))
    min_icr = max(half_floor(r["interest_cover"] * D("0.7")), D("2"))
    out = [f"Net debt / EBITDA not above {max_lev}x, tested every half-year (now {q(nd, 2)}x)",
           f"Interest cover (EBITDA / interest) at least {min_icr}x (now {q(r['interest_cover'], 2)}x)",
           "Debt service cover at least 1.2x on actual repayments"]
    if r["cfo_debt"] < D("0.15"):
        out.append("Quarterly receivables ageing and operating cash flow reporting (cash conversion is weak)")
    return out


def strengths_risks(c: Company, base: sc.Score) -> tuple[list[str], list[str]]:
    s, rk = [], []
    for ln in base.lines:
        f, txt = ln["factor"], f"{ln['factor'].name}: {sc.fmt(ln['factor'], ln['value'])}"
        if ln["score"] >= 8:
            s.append(txt + f" (scores {ln['score']}/10)")
        elif ln["score"] <= 4:
            rk.append(txt + f" (scores {ln['score']}/10). {f.why}")
    neg = [y for y in c.years[-5:] if c.v("cfo", y) < 0]
    if neg:
        rk.append(f"Operating cash flow was negative in FY{', FY'.join(map(str, neg))}.")
    dd0, dd1 = c.v("debtor_days", c.years[-3]), c.v("debtor_days")
    if dd1 - dd0 >= 15:
        rk.append(f"Debtor days rose from {dd0} to {dd1} in two years.")
    b0, b1 = c.v("borrowings", c.years[-3]), c.v("borrowings")
    if b0 > 0 and b1 > b0 * D("1.3"):
        rk.append(f"Borrowings rose from {crore(b0)} to {crore(b1)} in two years.")
    return s or ["No factor scores 8 or more."], rk or ["No factor scores 4 or less."]


def build(c: Company, s: sc.Settings = sc.Settings()) -> Memo:
    base = sc.score(c, s)
    st = sc.stress(c, s)
    combined = st[3]["score"]
    decision, reasons = decide(base, combined)
    strengths, risks = strengths_risks(c, base)
    trend = [(y, sc.score(c, s) if y == c.last else _score_fy(c, s, y)) for y in c.years[-5:]]
    return Memo(c, base, st, sc.what_moves_grade(c, base), decision, reasons, covenants(base, decision), strengths, risks, trend, s)


def _score_fy(c: Company, s: sc.Settings, fy: int) -> sc.Score:
    r = sc.ratios(c, s, fy=fy)
    lines, total = [], D(0)
    for f in sc.FACTORS:
        b = sc.band_score(f, r[f.key])
        pts = D(f.weight) * b / 10
        total += pts
        lines.append({"factor": f, "value": r[f.key], "score": b, "points": pts, "max": f.weight, "lost": f.weight - pts})
    g, label = sc.grade_of(total)
    return sc.Score(total, g, label, lines, r)


def _decision_chip(d: str) -> str:
    return chip(d, {"Approve": "ok", "Approve with covenants": "warn", "Decline": "bad"}[d])


def render(m: Memo) -> str:
    c, b = m.company, m.score
    lines = "".join(f"""<tr><td><b>{e(ln['factor'].name)}</b><div class="calc">{e(ln['factor'].why)}</div></td>
      <td class="n">{e(sc.fmt(ln['factor'], ln['value']))}</td><td class="n">{ln['score']}/10</td>
      <td style="width:28%"><div class="bar"><i style="width:{q(ln['points'] / ln['max'] * 100, 0)}%"></i></div></td>
      <td class="n">{q(ln['points'], 1)} / {ln['max']}</td></tr>""" for ln in b.lines)
    st_rows = [[x["case"], f"{q(x['interest_cover'], 2)}x", f"{q(x['net_debt_ebitda'], 2)}x", f"{q(x['dscr'], 2)}x",
                f"{q(x['score'].points, 1)}", chip(x["score"].grade, GRADE_KIND[x["score"].grade])] for x in m.stress]
    tr_rows = []
    for key, label in (("net_debt_ebitda", "Net debt / EBITDA"), ("interest_cover", "Interest cover"), ("dscr", "Debt service cover (proxy)"),
                       ("debt_equity", "Debt / equity"), ("margin", "EBITDA margin")):
        f = next(f for f in sc.FACTORS if f.key == key)
        tr_rows.append([label, *[sc.fmt(f, s_.ratios[key]) for _, s_ in m.trend]])
    tr_rows.append(["Score", *[f"{q(s_.points, 1)}" for _, s_ in m.trend]])
    tr_rows.append(["Grade", *[chip(s_.grade, GRADE_KIND[s_.grade]) for _, s_ in m.trend]])
    fin_rows = []
    for label, k in (("Sales", "sales"), ("EBITDA", "ebitda"), ("Interest", "interest"), ("Net profit", "net_profit"), ("Operating cash flow", "cfo"),
                     ("Borrowings", "borrowings"), ("Investments", "investments")):
        fin_rows.append([label, *[crore(c.v(k, y)) for y, _ in m.trend]])
    fin_rows.append(["Net worth", *[crore(c.equity(y)) for y, _ in m.trend]])
    r = b.ratios
    body = f"""<div class="crumb"><a href="index.html">Credit Risk Copilot</a> / {e(c.symbol)}</div>
<h1>Credit memo: {e(c.name)}</h1>
<p class="lede">{e(c.sector)} · FY{c.last} consolidated figures. Recommendation: {_decision_chip(m.decision)}</p>
<section class="panel"><div class="kpis">
 <div class="kpi"><b>{chip(b.grade, GRADE_KIND[b.grade])} {e(b.label)}</b><span>internal grade, {q(b.points, 1)}/100</span></div>
 <div class="kpi"><b>{crore(r['_debt'])}</b><span>borrowings</span></div>
 <div class="kpi"><b>{q(r['net_debt_ebitda'], 2)}x</b><span>net debt / EBITDA</span></div>
 <div class="kpi"><b>{q(r['interest_cover'], 2)}x</b><span>interest cover</span></div>
 <div class="kpi"><b>{q(r['dscr'], 2)}x</b><span>debt service cover (proxy)</span></div>
 <div class="kpi"><b>{pct(r['margin'])}</b><span>EBITDA margin</span></div>
</div></section>

<section class="panel"><div class="panel-head"><h2>Recommendation</h2><p>Approve on CR1-CR3 if cover stays at 2x+ under combined stress; decline on CR6-CR7 or stressed cover below 1.5x; otherwise covenants.</p></div>
<div class="grid2"><div class="pad"><p style="margin:0 0 8px">{_decision_chip(m.decision)}</p><ul style="margin:0;padding-left:18px">{''.join(f'<li>{e(x)}</li>' for x in m.reasons)}</ul></div>
<div class="pad"><h3>Proposed covenants</h3><ul style="margin:0;padding-left:18px">{''.join(f'<li>{e(x)}</li>' for x in m.covenants)}</ul></div></div></section>

<section class="panel"><div class="grid2"><div class="pad"><h3>Strengths</h3><ul style="margin:0;padding-left:18px">{''.join(f'<li>{e(x)}</li>' for x in m.strengths)}</ul></div>
<div class="pad"><h3>Risks</h3><ul style="margin:0;padding-left:18px">{''.join(f'<li>{e(x)}</li>' for x in m.risks)}</ul></div></div></section>

<section class="panel"><div class="panel-head"><h2>Why this grade</h2><p>Each factor's points out of its weight. The grade is their sum, so nothing is hidden.</p></div>
<div class="scroll"><table><thead><tr><th>Factor</th><th class="n">Value</th><th class="n">Score</th><th></th><th class="n">Points</th></tr></thead><tbody>{lines}
<tr><td><b>Total</b></td><td></td><td></td><td></td><td class="n"><b>{q(b.points, 1)} / 100</b></td></tr></tbody></table></div>
<div class="pad"><h3>What would move the grade up</h3><ul style="margin:0;padding-left:18px">{''.join(f'<li>{e(x)}</li>' for x in m.levers)}</ul></div></section>

<section class="panel"><div class="panel-head"><h2>Stress tests</h2><p>EBITDA shocks cut EBITDA and operating cash one for one; rate shocks add interest on all borrowings; tax is recomputed.</p></div>
{table(['Case', 'Interest cover', 'Net debt / EBITDA', 'Debt service cover', 'Score', 'Grade'], st_rows)}</section>

<section class="panel"><div class="panel-head"><h2>Five-year trend</h2><p>The same scorecard applied to each year</p></div>
{table(['', *[f'FY{y}' for y, _ in m.trend]], tr_rows)}</section>

<section class="panel"><div class="panel-head"><h2>Financials</h2><p>₹ crore, consolidated</p></div>
{table(['', *[f'FY{y}' for y, _ in m.trend]], fin_rows)}</section>

<section class="panel"><div class="pad note"><b>Method notes.</b> Net debt = borrowings − investments (the source has no separate cash line).
Debt service cover = (EBITDA − tax) ÷ (interest + borrowings ÷ {m.settings.repayment_years}), because the source gives no repayment schedule;
with real maturities, use those. Operating cash flow under Indian accounting is before interest paid. Grade bands: CR1 ≥85, CR2 ≥75, CR3 ≥65,
CR4 ≥55, CR5 ≥45, CR6 ≥35, CR7 below.</div></section>"""
    return page(f"Credit memo: {c.name}", body, f"Explainable credit scorecard and memo for {c.name}.", FOOT)


def render_index(memos: list[Memo]) -> str:
    rows = [[f'<a href="{e(m.company.symbol)}.html"><b>{e(m.company.name)}</b></a><br><span class="muted">{e(m.company.sector)}</span>',
             crore(m.score.ratios["_debt"]), f"{q(m.score.ratios['net_debt_ebitda'], 2)}x", f"{q(m.score.ratios['interest_cover'], 2)}x",
             f"{q(m.score.points, 1)}", chip(m.score.grade, GRADE_KIND[m.score.grade]),
             chip(m.stress[3]["score"].grade, GRADE_KIND[m.stress[3]["score"].grade]), _decision_chip(m.decision)]
            for m in sorted(memos, key=lambda m: -m.score.points)]
    body = f"""<h1>Credit Risk Copilot</h1>
<p class="lede">An explainable credit scorecard and credit memo for Indian corporate borrowers. Eight factors (leverage, interest cover, debt service,
gearing, cash flow, margin, stability, scale) add up to a grade out of 100, so every grade can be traced point by point, stress-tested and explained.</p>
<section class="panel"><div class="panel-head"><h2>Borrowers</h2><p>Latest reported year. Open one for the full memo.</p></div>
{table(['Borrower', 'Borrowings', 'Net debt / EBITDA', 'Interest cover', 'Score', 'Grade', 'Grade under stress', 'Recommendation'], rows)}</section>
<section class="panel"><div class="pad note">The featured memo is <a href="KEC.html">KEC International</a>, a leveraged mid-cap EPC contractor.
"Grade under stress" applies EBITDA −20% and interest rates +2 points together.</div></section>"""
    return page("Credit Risk Copilot: explainable credit memos", body, "Explainable credit scorecard, stress tests and covenants for Indian borrowers.", FOOT)
