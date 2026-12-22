"""creditcopilot: command line.

    creditcopilot list
    creditcopilot memo KEC                    grade, reasons, covenants and stress results
    creditcopilot memo KEC --repayment-years 7
    creditcopilot site                        rebuild docs/
"""
from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path

from . import memo
from . import scorecard as sc
from .fin import load, q

ROOT = Path(__file__).resolve().parent.parent
DATA, DOCS = ROOT / "data", ROOT / "docs"


def build_site(out: Path = DOCS, data: Path = DATA) -> list[Path]:
    memos = [memo.build(c) for c in load(data).values()]
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for m in memos:
        p = out / f"{m.company.symbol}.html"
        p.write_text(memo.render(m), encoding="utf-8")
        paths.append(p)
    (out / "index.html").write_text(memo.render_index(memos), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="creditcopilot", description="Explainable credit scorecard and memo.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    m = sub.add_parser("memo")
    m.add_argument("symbol")
    m.add_argument("--repayment-years", type=Decimal, default=Decimal(5))
    sub.add_parser("site")
    a = ap.parse_args(argv)
    if a.cmd == "site":
        print(f"wrote {len(build_site()) + 1} pages to {DOCS}")
        return 0
    u = load(DATA)
    if a.cmd == "list":
        for c in u.values():
            print(f"{c.symbol:12} {c.name}")
        return 0
    c = u.get(a.symbol.upper())
    if not c:
        raise SystemExit(f"{a.symbol} is not in the data")
    x = memo.build(c, sc.Settings(repayment_years=a.repayment_years))
    print(f"{c.name}: grade {x.score.grade} ({x.score.label}), {q(x.score.points, 1)}/100 -> {x.decision}")
    for ln in x.score.lines:
        print(f"  {ln['factor'].name:36} {sc.fmt(ln['factor'], ln['value']):>12}  {ln['score']:>2}/10  {q(ln['points'], 1):>5}/{ln['max']}")
    print("Stress:")
    for s in x.stress:
        print(f"  {s['case']:40} cover {q(s['interest_cover'], 2)}x  grade {s['score'].grade}")
    print("Covenants:\n  " + "\n  ".join(x.covenants))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
