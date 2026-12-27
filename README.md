# Credit Risk Copilot

> This project is **Episode 12: The borrower on thin ice** of [Alpha Analyst](https://alpha-analyst.github.io/#ep-credit-risk-copilot), my portfolio told as a manga.

**Live credit memos:** https://alpha-analyst.github.io/credit-risk-copilot/

An explainable credit scorecard and credit memo for Indian corporate borrowers. Eight factors add up to a score out of 100,
so every grade can be traced point by point, stress-tested, and turned into a lending recommendation with covenants.
The featured memo is **KEC International**, a leveraged mid-cap EPC contractor.

![KEC International credit memo](docs/screenshot.png)

## The scorecard

| Factor | Weight | What it measures |
|---|---|---|
| Net debt / EBITDA | 25 | Years of operating profit needed to repay net debt |
| Interest cover (EBITDA / interest) | 20 | Room to keep paying interest if profits fall |
| Debt service cover (proxy) | 15 | (EBITDA − tax) ÷ (interest + borrowings ÷ 5) |
| Debt / equity | 10 | Lenders' funding compared with owners' |
| Operating cash flow / debt | 10 | 3-year average operating cash against debt |
| EBITDA margin | 10 | Profit cushion per rupee of sales |
| Margin stability | 5 | 5-year range of the margin |
| Scale | 5 | Sales |

Each ratio maps to a 1–10 score through fixed bands (in `creditcopilot/scorecard.py`); points = weight × score ÷ 10.
Grades: CR1 ≥85 · CR2 ≥75 · CR3 ≥65 · CR4 ≥55 · CR5 ≥45 · CR6 ≥35 · CR7 below.

**Explainability.** Because the model is additive, the memo shows each factor's points out of its weight, and the copilot works
out which single improvement would reach the next grade ("Net debt / EBITDA from 2.88x to 1.00x would add 10 points").

**Stress tests.** EBITDA −20%, rates +2 points, both together, and a severe case (EBITDA −35%, rates +3 points), with tax recomputed.

**Recommendation rule.** Approve on CR1–CR3 if interest cover stays at 2x or more under the combined stress; decline on CR6–CR7
or if stressed cover falls below 1.5x; otherwise approve with covenants (maximum net debt / EBITDA, minimum interest cover,
minimum DSCR, and cash-flow reporting when cash conversion is weak).

## Results on the bundled data

| Borrower | Net debt / EBITDA | Interest cover | Score | Grade | Recommendation |
|---|---|---|---|---|---|
| Cera Sanitaryware | net cash | 43x | 92.0 | CR1 | Approve |
| Kajaria Ceramics | 0.22x | 38x | 91.0 | CR1 | Approve |
| Somany Ceramics | 1.39x | 5.4x | 69.0 | CR3 | Approve |
| Kalpataru Projects | 1.46x | 3.5x | 63.5 | CR4 | Approve with covenants |
| Century Plyboards | 2.70x | 5.8x | 52.0 | CR5 | Approve with covenants |
| KEC International | 2.88x | 2.1x | 36.5 | CR6 | Decline |

KEC's leverage alone is not extreme; the decline comes from thin cover (2.1x, 1.5x under stress), negative operating cash flow
in FY2022 and FY2026, debtor days up from 76 to 101, and borrowings up 36% in two years.

## Data

Twelve years of consolidated annual figures (₹ crore) for six NSE companies from Screener.in's annual tables, compiled from
company filings. Every company-year passes accounting checks on load (balance sheet balances, liabilities and assets add up,
PBT ties to EBITDA). The source has no cash line or repayment schedule, so net debt is borrowings − investments and DSCR assumes
even repayment over 5 years (`--repayment-years` changes it). Verify against the annual report before relying on any figure.

## Run it

```bash
pip install -e ".[dev]"
creditcopilot memo KEC                       # grade, factor points, stress, covenants
creditcopilot memo KPIL --repayment-years 7
creditcopilot site                           # rebuild docs/
pytest -q                                    # 11 tests
```

## Limits

* Bands and weights are judgements, not fitted on default data; the grade is an internal-style score, not an agency rating.
* No probability of default is given, because nothing here is calibrated on defaults.
* Annual figures only: no maturity profile, contingent liabilities, guarantees or group support.

MIT licence. Not lending advice.
