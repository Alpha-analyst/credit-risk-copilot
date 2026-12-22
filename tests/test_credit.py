from decimal import Decimal as D
from pathlib import Path

import pytest

from creditcopilot import memo
from creditcopilot import scorecard as sc
from creditcopilot.cli import build_site, main
from creditcopilot.fin import check, load

U = load(Path(__file__).resolve().parent.parent / "data")


def test_data_balances():
    assert all(check(c) == [] for c in U.values())


def test_weights_sum_to_100_and_bands_are_monotone():
    assert sum(f.weight for f in sc.FACTORS) == 100
    for f in sc.FACTORS:
        assert len(f.bands) == 9
        assert list(f.bands) == sorted(f.bands, reverse=f.higher_is_better)


def test_band_score_edges():
    f = next(f for f in sc.FACTORS if f.key == "interest_cover")
    assert sc.band_score(f, D(20)) == 10 and sc.band_score(f, D(15)) == 10
    assert sc.band_score(f, D("14.9")) == 9 and sc.band_score(f, D("1.4")) == 1
    g = next(f for f in sc.FACTORS if f.key == "net_debt_ebitda")
    assert sc.band_score(g, D(-1)) == 10 and sc.band_score(g, D(6)) == 1


def test_kec_ratios_by_hand():
    r = sc.ratios(U["KEC"])
    assert abs(r["net_debt_ebitda"] - D(5378) / D(1869)) < D("1e-20")
    assert abs(r["interest_cover"] - D(1869) / D(872)) < D("1e-20")
    tax = D(789) * D(23) / 100
    assert abs(r["dscr"] - (D(1869) - tax) / (D(872) + D(5378) / 5)) < D("1e-20")


def test_score_is_sum_of_points():
    for c in U.values():
        s = sc.score(c)
        assert s.points == sum(ln["points"] for ln in s.lines)
        assert 0 <= s.points <= 100


def test_grades_rank_sensibly():
    pts = {k: sc.score(c).points for k, c in U.items()}
    assert pts["CERA"] > pts["SOMANYCERA"] > pts["KEC"]
    assert sc.score(U["KEC"]).grade in ("CR6", "CR7")


def test_stress_only_makes_things_worse():
    for c in U.values():
        st = sc.stress(c)
        assert st[0]["score"].points >= st[3]["score"].points >= st[4]["score"].points
        assert st[0]["interest_cover"] >= st[1]["interest_cover"]


def test_decision_rule():
    m = memo.build(U["KEC"])
    assert m.decision == "Decline" and m.covenants[0].startswith("None")
    assert memo.build(U["CERA"]).decision == "Approve"
    k = memo.build(U["KPIL"])
    assert k.decision == "Approve with covenants" and any("Net debt / EBITDA" in x for x in k.covenants)


def test_levers_name_a_factor():
    m = memo.build(U["SOMANYCERA"])
    assert m.levers and ("points" in m.levers[0] or "several" in m.levers[0])


def test_repayment_assumption_changes_dscr():
    a = sc.ratios(U["KPIL"], sc.Settings(repayment_years=D(3)))["dscr"]
    b = sc.ratios(U["KPIL"], sc.Settings(repayment_years=D(8)))["dscr"]
    assert b > a


def test_site_and_cli(tmp_path, capsys):
    paths = build_site(tmp_path)
    assert len(paths) == 6 and "Why this grade" in (tmp_path / "KEC.html").read_text(encoding="utf-8")
    assert main(["memo", "kpil", "--repayment-years", "7"]) == 0
    assert "grade" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["memo", "nope"])
