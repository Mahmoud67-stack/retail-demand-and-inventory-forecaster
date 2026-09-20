import json
import math
import sqlite3
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

from retail_forecaster import (
    COLS,
    DEFAULT_EXCESS,
    DEFAULT_LEAD,
    DEFAULT_REVIEW,
    DEFAULT_SERVICE,
    validate,
)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return " ".join(self.parts)


def fixture(path, extra=None):
    rows = []
    for day in range(1, 31):
        for product, qty in [("A", day % 5 + 2), ("B", day % 3 + 1)]:
            rows.append(["1", product, product, qty, f"2024-01-{day:02d}", 2, "1", "UK"])
    rows += [
        ["C1", "A", "A", 3, "2024-02-01", 2, "1", "UK"],
        ["2", "", "bad", 4, "2024-02-02", 2, "1", "UK"],
        ["3", "B", "B", -2, "2024-02-02", 2, "1", "UK"],
        ["4", "A", "A", 5, "2024-02-03", 0, "1", "UK"],
    ]
    if extra:
        rows.extend(extra)
    pd.DataFrame(rows, columns=COLS).to_csv(path, index=False)


def test_validation_rejects_missing(tmp_path):
    path = tmp_path / "bad.csv"
    pd.DataFrame({"x": [1]}).to_csv(path, index=False)
    try:
        validate(path)
        assert False
    except ValueError:
        pass


def test_cli_pipeline(tmp_path):
    raw = tmp_path / "x.csv"
    fixture(raw)
    db = tmp_path / "x.db"
    fc = tmp_path / "f.csv"
    rec = tmp_path / "r.csv"
    stock = tmp_path / "stock.csv"
    stock.write_text("product_id,current_stock\nA,0\nB,9999\n")
    html_out = tmp_path / "report.html"
    py = [sys.executable, str(Path(__file__).resolve().parents[1] / "retail_forecaster.py")]
    subprocess.check_call(py + ["validate", "--input", str(raw)])
    subprocess.check_call(py + ["prepare", "--input", str(raw), "--db", str(db)])
    subprocess.check_call(py + ["forecast", "--db", str(db), "--output", str(fc)])
    subprocess.check_call(
        py
        + [
            "recommend",
            "--forecasts",
            str(fc),
            "--output",
            str(rec),
            "--stock-file",
            str(stock),
            "--lead-time",
            "7",
            "--review-period",
            "7",
            "--service-factor",
            "1.65",
            "--excess-threshold",
            "2",
        ]
    )
    subprocess.check_call(
        py
        + [
            "report",
            "--db",
            str(db),
            "--forecasts",
            str(fc),
            "--recommendations",
            str(rec),
            "--output",
            str(html_out),
        ]
    )
    con = sqlite3.connect(db)
    names = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
    assert {"transactions", "daily_demand", "metadata"} <= names
    assert con.execute("select count(*) from transactions").fetchone()[0] == 60
    dropped = json.loads(
        con.execute("select value from metadata where key='dropped_json'").fetchone()[0]
    )
    assert dropped["cancelled"] == 1
    assert dropped["missing_product"] == 1
    assert dropped["nonpositive_qty"] == 1
    assert dropped["invalid_price"] == 1
    a_sum = con.execute("select sum(demand) from daily_demand where product_id='A'").fetchone()[0]
    assert a_sum == sum(day % 5 + 2 for day in range(1, 31))
    con.close()
    f = pd.read_csv(fc)
    assert f.groupby("product_id", group_keys=False)["date"].apply(
        lambda s: s.is_monotonic_increasing
    ).all()
    assert (f.train_end < f.test_start).all()
    assert f.mae.map(math.isfinite).all() and f.rmse.map(math.isfinite).all()
    assert "future_mean_demand" in f.columns
    feat = pd.read_csv(fc.with_name("f_features.csv"))
    assert {"lag1", "roll7", "zero_streak", "adi"} <= set(feat.columns)
    a = feat[feat.product_id == "A"].reset_index(drop=True)
    assert float(a.loc[1, "lag1"]) == float(a.loc[0, "demand"])
    assert float(a.loc[2, "roll7"]) == float(a.loc[0:1, "demand"].mean())
    assert float(a.loc[1, "lag1"]) != float(a.loc[1, "demand"])
    rr = pd.read_csv(rec)
    assert set(rr.product_id) == set(f.product_id)
    assert (rr.reorder_point >= 0).all() and (rr.order_up_to >= 0).all()
    assert "excess_threshold" in rr.columns
    for _, row in rr.iterrows():
        g = f[f.product_id == row.product_id]
        m = float(g.future_mean_demand.iloc[0])
        s = float(g.future_std_demand.iloc[0])
        safety = DEFAULT_SERVICE * s * math.sqrt(DEFAULT_LEAD)
        rop = max(0.0, m * DEFAULT_LEAD + safety)
        target = max(0.0, m * (DEFAULT_LEAD + DEFAULT_REVIEW) + safety)
        assert row.reorder_point == math.ceil(rop)
        assert row.order_up_to == math.ceil(target)
        if row.current_stock < rop:
            assert row.flag == "POSSIBLE_STOCKOUT"
        elif row.current_stock > DEFAULT_EXCESS * target:
            assert row.flag == "POSSIBLE_EXCESS"
    parser = _Text()
    parser.feed(html_out.read_text(encoding="utf-8"))
    text = parser.text()
    assert "Data quality" in text
    assert "Forecast evaluation metrics" in text
    assert "Assumptions" in text
    assert "Product recommendations" in text
    assert "POSSIBLE_STOCKOUT" in text and "POSSIBLE_EXCESS" in text
    assert "A" in text


def test_fetch_cli_mocked(tmp_path):
    out = tmp_path / "raw.csv"
    frame = pd.DataFrame(
        [["1", "A", "A", 1, "2024-01-01", 1.0, "1", "UK"]],
        columns=COLS,
    )
    fake = MagicMock()
    fake.data.features = frame
    py = str(Path(__file__).resolve().parents[1] / "retail_forecaster.py")
    # Patch where the CLI process resolves the symbol after `from ucimlrepo import fetch_ucirepo`.
    # Subprocess cannot inherit in-process mocks of ucimlrepo; exercise fetch via direct call
    # under the same import path the module uses, then still run validate CLI offline.
    with patch("ucimlrepo.fetch_ucirepo", return_value=fake):
        import retail_forecaster as rf

        rf.fetch(out)
    got = pd.read_csv(out)
    assert list(got.columns) == COLS
    subprocess.check_call([sys.executable, py, "validate", "--input", str(out)], cwd=tmp_path)
    # Also exercise the fetch subparser wiring without network by invoking main argv path
    # after binding fetch_ucirepo on the already-imported module.
    incomplete = pd.DataFrame([["1", "A", "A", 1, "2024-01-01", 1.0, "UK"]], columns=COLS[:-1])
    fake2 = MagicMock()
    fake2.data.features = incomplete
    with patch("ucimlrepo.fetch_ucirepo", return_value=fake2):
        import retail_forecaster as rf

        try:
            rf.fetch(tmp_path / "bad.csv")
            assert False
        except ValueError:
            pass
    # CLI fetch entrypoint with patched dependency imported inside fetch()
    out2 = tmp_path / "raw2.csv"
    fake3 = MagicMock()
    fake3.data.features = frame.copy()
    with patch.dict("sys.modules", {"ucimlrepo": MagicMock(fetch_ucirepo=MagicMock(return_value=fake3))}):
        # Re-import path: call main with argv as the CLI would
        import retail_forecaster as rf

        # fetch does `from ucimlrepo import fetch_ucirepo` — patch that name on a fake module
        fake_mod = MagicMock()
        fake_mod.fetch_ucirepo = MagicMock(return_value=fake3)
        with patch.dict("sys.modules", {"ucimlrepo": fake_mod}):
            old = sys.argv
            try:
                sys.argv = [py, "fetch", "--output", str(out2)]
                rf.main()
            finally:
                sys.argv = old
    assert out2.is_file()
    assert list(pd.read_csv(out2).columns) == COLS
