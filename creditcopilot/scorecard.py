"""Explainable credit scorecard for corporate borrowers.

Each factor turns one ratio into a 1-10 score through fixed bands, and the weighted sum (0-100) maps to an internal
grade. Because the model is additive, every grade can be read as "how many points each factor earned", and the
copilot can say which change would move the grade. Bands and weights are judgements, printed on every memo.
This is an internal-style grade for learning, not a rating from a credit rating agency.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from .fin import Company, div, q

D = Decimal


@dataclass(frozen=True)
class Factor:
    key: str
    name: str
    weight: int                       # points out of 100
    bands: tuple[Decimal, ...]        # thresholds for scores 10, 9, ... (9 thresholds)
    higher_is_better: bool
    unit: str
    why: str


FACTORS = (
    Factor("net_debt_ebitda", "Net debt / EBITDA", 25, tuple(D(x) for x in ("0", "0.5", "1", "1.5", "2", "2.5", "3", "4", "5")), False, "x",
           "How many years of operating profit it would take to repay net debt."),
    Factor("interest_cover", "Interest cover (EBITDA / interest)", 20, tuple(D(x) for x in ("15", "10", "7", "5", "4", "3", "2.5", "2", "1.5")), True, "x",
           "Room to keep paying interest if profits fall."),
    Factor("dscr", "Debt service cover (proxy)", 15, tuple(D(x) for x in ("3", "2.5", "2", "1.75", "1.5", "1.3", "1.2", "1.1", "1")), True, "x",
           "EBITDA less tax, against interest plus an assumed yearly principal repayment."),
    Factor("debt_equity", "Debt / equity", 10, tuple(D(x) for x in ("0.1", "0.25", "0.5", "0.75", "1", "1.25", "1.5", "2", "3")), False, "x",
           "How much of the balance sheet lenders fund compared with owners."),
    Factor("cfo_debt", "Operating cash flow / debt", 10, tuple(D(x) for x in ("1", "0.6", "0.4", "0.3", "0.2", "0.15", "0.1", "0.05", "0")), True, "x",
           "Share of debt that one year's operating cash could repay (3-year average)."),
    Factor("margin", "EBITDA margin", 10, tuple(D(x) for x in ("0.25", "0.2", "0.17", "0.14", "0.12", "0.1", "0.08", "0.06", "0.04")), True, "%",
           "Profit cushion per rupee of sales."),
    Factor("margin_stability", "Margin stability (5-year range)", 5, tuple(D(x) for x in ("0.01", "0.02", "0.03", "0.04", "0.05", "0.06", "0.08", "0.1", "0.12")), False, "%",
           "How much the margin has swung; steadier earnings carry less risk."),
    Factor("scale", "Scale (sales)", 5, tuple(D(x) for x in ("50000", "25000", "15000", "10000", "5000", "3000", "2000", "1000", "500")), True, "₹ cr",
           "Larger borrowers usually have more ways to raise money."),
)
assert sum(f.weight for f in FACTORS) == 100

GRADES = ((D(85), "CR1", "Very strong"), (D(75), "CR2", "Strong"), (D(65), "CR3", "Adequate"), (D(55), "CR4", "Moderate"),
          (D(45), "CR5", "Weak"), (D(35), "CR6", "Very weak"), (D(0), "CR7", "Distressed"))


@dataclass(frozen=True)
class Settings:
    repayment_years: Decimal = D("5")      # DSCR assumes debt is repaid evenly over this many years (no maturity data in the source)
    tax_rate: Decimal = D("0.2517")


def ratios(c: Company, s: Settings = Settings(), ebitda_shock: Decimal = D(0), rate_shock: Decimal = D(0), fy: int | None = None) -> dict:
    """Credit ratios for the latest year (or fy). Shocks: EBITDA falls by ebitda_shock; interest rises by rate_shock on all borrowings."""
    fy = fy or c.last
    ebitda = c.v("ebitda", fy) * (1 - ebitda_shock)
    debt = c.v("borrowings", fy)
    interest = c.v("interest", fy) + debt * rate_shock
    net_debt = debt - c.v("investments", fy)
    ys = [y for y in c.years if y <= fy][-3:]
    cfo3 = div(sum(c.v("cfo", y) for y in ys), D(len(ys)))
    cfo_base = c.v("cfo", fy)
    cfo = cfo_base - (c.v("ebitda", fy) - ebitda)        # Indian GAAP: operating cash flow is before interest paid
    pbt = c.v("pbt", fy) - (c.v("ebitda", fy) - ebitda) - (interest - c.v("interest", fy))
    tax = max(pbt, D(0)) * c.v("tax_pct", fy) / 100 if c.v("tax_pct", fy) > 0 else D(0)
    principal = div(debt, s.repayment_years)
    service = interest + principal
    cash_for_service = ebitda - tax
    margins = [c.margin(y) for y in [y for y in c.years if y <= fy][-5:]]
    return {
        "net_debt_ebitda": div(net_debt, ebitda) if ebitda > 0 else D(99),
        "interest_cover": div(ebitda, interest) if interest > 0 else D(99),
        "dscr": div(cash_for_service, service) if service > 0 else D(99),
        "debt_equity": div(debt, c.equity(fy)),
        "cfo_debt": div(cfo3 - (c.v("ebitda", fy) - ebitda), debt) if debt > 0 else D(99),
        "margin": div(ebitda, c.v("sales", fy)),
        "margin_stability": max(margins) - min(margins),
        "scale": c.v("sales", fy),
        "_net_debt": net_debt, "_ebitda": ebitda, "_interest": interest, "_debt": debt, "_cfo": cfo, "_principal": principal, "_tax": tax,
    }


def band_score(f: Factor, value: Decimal) -> int:
    for i, t in enumerate(f.bands):
        if (value >= t) if f.higher_is_better else (value <= t):
            return 10 - i
    return 1


def grade_of(points: Decimal) -> tuple[str, str]:
    for floor, g, label in GRADES:
        if points >= floor:
            return g, label
    return GRADES[-1][1], GRADES[-1][2]


@dataclass
class Score:
    points: Decimal
    grade: str
    label: str
    lines: list[dict]
    ratios: dict


def score(c: Company, s: Settings = Settings(), **shock) -> Score:
    r = ratios(c, s, **shock)
    lines, total = [], D(0)
    for f in FACTORS:
        sc = band_score(f, r[f.key])
        pts = D(f.weight) * sc / 10
        total += pts
        lines.append({"factor": f, "value": r[f.key], "score": sc, "points": pts, "max": f.weight, "lost": f.weight - pts})
    g, label = grade_of(total)
    return Score(total, g, label, lines, r)


def next_band(f: Factor, value: Decimal) -> tuple[Decimal, int] | None:
    sc = band_score(f, value)
    if sc == 10:
        return None
    return f.bands[10 - sc - 1], sc + 1


def what_moves_grade(c: Company, base: Score) -> list[str]:
    """Plain-language levers: the single-factor improvements that reach the next grade, cheapest first."""
    floors = [g[0] for g in GRADES]
    nxt = [fl for fl in floors if fl > base.points]
    if not nxt:
        return ["Already in the top grade."]
    need = min(nxt) - base.points
    out = []
    for ln in sorted(base.lines, key=lambda x: -x["lost"]):
        f = ln["factor"]
        nb = next_band(f, ln["value"])
        if not nb:
            continue
        gain = D(f.weight) / 10
        steps, val, sc, total_gain = [], ln["value"], ln["score"], D(0)
        while total_gain < need and sc < 10:
            t, sc = next_band(f, val)[0], sc + 1
            val = t
            total_gain += gain
            steps.append(t)
        if total_gain >= need:
            out.append(f"{f.name}: from {fmt(f, ln['value'])} to {fmt(f, steps[-1])} would add {q(total_gain, 1)} points and reach the next grade.")
    return out[:3] or ["No single factor can reach the next grade on its own; several must improve together."]


def fmt(f: Factor, v: Decimal) -> str:
    if f.unit == "%":
        return f"{q(v * 100, 1)}%"
    if f.unit == "₹ cr":
        from .fin import crore
        return crore(v)
    return f"{q(v, 2)}x"


def stress(c: Company, s: Settings = Settings()) -> list[dict]:
    cases = [("Base", D(0), D(0)), ("EBITDA −20%", D("0.2"), D(0)), ("Rates +2 points", D(0), D("0.02")),
             ("EBITDA −20% and rates +2 points", D("0.2"), D("0.02")), ("Severe: EBITDA −35%, rates +3 points", D("0.35"), D("0.03"))]
    out = []
    for name, e, rt in cases:
        sc = score(c, s, ebitda_shock=e, rate_shock=rt)
        out.append({"case": name, "score": sc, "interest_cover": sc.ratios["interest_cover"], "net_debt_ebitda": sc.ratios["net_debt_ebitda"],
                    "dscr": sc.ratios["dscr"]})
    return out


def with_settings(**kw) -> Settings:
    return replace(Settings(), **{k: D(v) for k, v in kw.items()})
