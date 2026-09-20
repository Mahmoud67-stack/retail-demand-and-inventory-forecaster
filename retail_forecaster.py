from __future__ import annotations

import argparse
import html
import json
import math
import sqlite3
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

COLS = [
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
]

DEFAULT_LEAD = 7
DEFAULT_REVIEW = 7
DEFAULT_SERVICE = 1.65
DEFAULT_EXCESS = 2.0
DEFAULT_FORECAST_HORIZON = 28
MODEL_PARAMS = {"n_estimators": 50, "random_state": 7, "n_jobs": 1}


def validate(path):
    df = pd.read_csv(path)
    missing = [c for c in COLS if c not in df.columns]
    if missing:
        raise ValueError("Missing required columns: " + ",".join(missing))
    for c in ("Quantity", "UnitPrice"):
        if not pd.to_numeric(df[c], errors="coerce").notna().all():
            raise ValueError("Invalid numeric column " + c)
    if pd.to_datetime(df["InvoiceDate"], errors="coerce").isna().any():
        raise ValueError("Invalid datetime column InvoiceDate")
    return df


def fetch(out):
    from ucimlrepo import fetch_ucirepo

    data = fetch_ucirepo(id=352)
    frame = data.data.features.copy()
    missing = [c for c in COLS if c not in frame.columns]
    if missing:
        raise ValueError("Missing required columns: " + ",".join(missing))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(out).with_suffix(".tmp.csv")
    frame[COLS].to_csv(tmp, index=False)
    validate(tmp)
    Path(out).write_text(tmp.read_text(encoding="utf-8"), encoding="utf-8")
    tmp.unlink(missing_ok=True)


def prepare(inp, db):
    df = validate(inp)
    con = sqlite3.connect(db)
    con.execute("drop table if exists transactions")
    con.execute("drop table if exists daily_demand")
    con.execute("drop table if exists metadata")
    con.execute(
        "create table transactions(invoice text, product_id text, description text, "
        "quantity real, invoice_date text, unit_price real, customer_id text, country text)"
    )
    rows = []
    dropped = {"cancelled": 0, "missing_product": 0, "nonpositive_qty": 0, "invalid_price": 0}
    for r in df.itertuples(index=False):
        dt = pd.to_datetime(r.InvoiceDate, errors="coerce")
        if pd.isna(dt):
            continue
        if str(r.InvoiceNo).startswith("C"):
            dropped["cancelled"] += 1
            continue
        if pd.isna(r.StockCode) or str(r.StockCode).strip() == "":
            dropped["missing_product"] += 1
            continue
        if float(r.Quantity) <= 0:
            dropped["nonpositive_qty"] += 1
            continue
        if float(r.UnitPrice) <= 0:
            dropped["invalid_price"] += 1
            continue
        rows.append(
            (
                str(r.InvoiceNo),
                str(r.StockCode),
                str(r.Description),
                float(r.Quantity),
                dt.isoformat(),
                float(r.UnitPrice),
                str(r.CustomerID),
                str(r.Country),
            )
        )
    con.executemany("insert into transactions values (?,?,?,?,?,?,?,?)", rows)
    con.execute(
        "create table daily_demand as select product_id,date(invoice_date) day,"
        "sum(quantity) demand from transactions group by product_id,date(invoice_date)"
    )
    con.execute("create table metadata(key text primary key,value text)")
    con.executemany(
        "insert into metadata values (?,?)",
        [
            ("source", "UCI Online Retail / ucimlrepo id 352"),
            (
                "cleaning",
                "cancelled, nonpositive quantity/price, missing product and invalid dates removed",
            ),
            ("dropped_json", json.dumps(dropped)),
            ("kept_transactions", str(len(rows))),
        ],
    )
    con.commit()
    con.close()


def _calendar_grid(g: pd.DataFrame) -> pd.DataFrame:
    g = g.copy()
    g["date"] = pd.to_datetime(g.day)
    start, end = g.date.min(), g.date.max()
    idx = pd.date_range(start, end, freq="D")
    filled = g.set_index("date").reindex(idx)
    filled["product_id"] = g.product_id.iloc[0]
    filled["demand"] = filled["demand"].fillna(0.0)
    filled["day"] = filled.index.strftime("%Y-%m-%d")
    filled = filled.reset_index(drop=True)
    prior = filled.demand.shift(1)
    filled["lag1"] = prior.fillna(0.0)
    filled["roll7"] = prior.rolling(7, min_periods=1).mean().fillna(0.0)
    filled["zero_streak"] = (
        filled.demand.eq(0).groupby(filled.demand.ne(0).cumsum()).cumsum().shift(1).fillna(0)
    )
    filled["adi"] = (
        prior.rolling(14, min_periods=1)
        .apply(lambda s: len(s) / max(1, int((s > 0).sum())), raw=False)
        .fillna(1.0)
    )
    filled["dow"] = pd.to_datetime(filled.day).dt.dayofweek
    filled["month"] = pd.to_datetime(filled.day).dt.month
    filled["dom"] = pd.to_datetime(filled.day).dt.day
    return filled


def _next_feature_row(history: list[float], next_date: pd.Timestamp) -> dict[str, float]:
    prior = pd.Series(history, dtype=float)
    lag1 = float(prior.iloc[-1])
    roll7 = float(prior.iloc[-7:].mean())
    zero_streak = 0.0
    for value in reversed(history):
        if float(value) == 0.0:
            zero_streak += 1.0
        else:
            break
    recent = pd.Series(history[-14:], dtype=float)
    adi = float(len(recent) / max(1, int((recent > 0).sum()))) if len(recent) else 1.0
    return {
        "lag1": lag1,
        "roll7": roll7,
        "dow": float(next_date.dayofweek),
        "month": float(next_date.month),
        "dom": float(next_date.day),
        "zero_streak": zero_streak,
        "adi": adi,
    }


def _future_forecast(model, g: pd.DataFrame, horizon: int = DEFAULT_FORECAST_HORIZON) -> list[float]:
    history = [float(v) for v in g["demand"].tolist()]
    current_date = pd.to_datetime(g["day"].iloc[-1])
    preds: list[float] = []
    for step in range(1, horizon + 1):
        next_date = current_date + pd.Timedelta(days=step)
        feat = pd.DataFrame([_next_feature_row(history, next_date)])
        pred = max(0.0, float(model.predict(feat)[0]))
        preds.append(pred)
        history.append(pred)
    return preds


def forecast(db, out):
    con = sqlite3.connect(db)
    d = pd.read_sql_query(
        "select product_id,day,demand from daily_demand order by product_id,day", con
    )
    con.close()
    results = []
    features_rows = []
    x = ["lag1", "roll7", "dow", "month", "dom", "zero_streak", "adi"]
    for pid, g in d.groupby("product_id"):
        g = _calendar_grid(g)
        n = len(g)
        if n < 10:
            continue
        cut = max(1, int(n * 0.8))
        train, test = g.iloc[:cut], g.iloc[cut:]
        if len(test) == 0:
            continue
        assert train.day.max() < test.day.min()
        model = RandomForestRegressor(**MODEL_PARAMS).fit(train[x], train.demand)
        pred = model.predict(test[x])
        mae = mean_absolute_error(test.demand, pred)
        rmse = math.sqrt(mean_squared_error(test.demand, pred))
        full_model = RandomForestRegressor(**MODEL_PARAMS).fit(g[x], g.demand)
        future_preds = _future_forecast(full_model, g)
        future_mean = float(pd.Series(future_preds, dtype=float).mean())
        future_std = float(pd.Series(future_preds, dtype=float).std(ddof=0) or 0.0)
        for i, (_, row) in enumerate(test.iterrows()):
            results.append(
                {
                    "product_id": pid,
                    "date": row.day,
                    "actual": float(row.demand),
                    "prediction": float(pred[i]),
                    "train_end": train.day.max(),
                    "test_start": test.day.min(),
                    "mean_demand": float(train.demand.mean()),
                    "std_demand": float(train.demand.std(ddof=0) or 0.0),
                    "future_mean_demand": future_mean,
                    "future_std_demand": future_std,
                    "future_horizon_days": DEFAULT_FORECAST_HORIZON,
                    "mae": float(mae),
                    "rmse": float(rmse),
                    "model_params": json.dumps(MODEL_PARAMS),
                    "features": ",".join(x),
                    "cutoff": train.day.max(),
                }
            )
        for _, row in g.iterrows():
            features_rows.append(
                {
                    "product_id": pid,
                    "day": row.day,
                    "demand": float(row.demand),
                    "lag1": float(row.lag1),
                    "roll7": float(row.roll7),
                    "zero_streak": float(row.zero_streak),
                    "adi": float(row.adi),
                }
            )
    outp = Path(out)
    pd.DataFrame(results).sort_values(["product_id", "date"]).to_csv(outp, index=False)
    feat_path = outp.with_name(outp.stem + "_features.csv")
    pd.DataFrame(features_rows).to_csv(feat_path, index=False)


def recommend(
    inp,
    out,
    stock_file=None,
    lead_time=DEFAULT_LEAD,
    review_period=DEFAULT_REVIEW,
    service_factor=DEFAULT_SERVICE,
    excess_threshold=DEFAULT_EXCESS,
):
    if lead_time <= 0 or review_period <= 0:
        raise ValueError("Lead time and review period must be positive")
    if not math.isfinite(service_factor) or service_factor < 0:
        raise ValueError("Service factor must be finite and nonnegative")
    if not math.isfinite(excess_threshold) or excess_threshold <= 0:
        raise ValueError("Excess threshold must be finite and positive")
    d = pd.read_csv(inp)
    stock = {}
    if stock_file:
        stock_rows = pd.read_csv(stock_file)
        required = {"product_id", "current_stock"}
        if not required <= set(stock_rows.columns):
            raise ValueError("Stock file requires product_id and current_stock columns")
        for r in stock_rows.itertuples(index=False):
            value = float(r.current_stock)
            if not math.isfinite(value) or value < 0:
                raise ValueError("Current stock must be finite and nonnegative")
            stock[str(r.product_id)] = value
    rows = []
    for pid, g in d.groupby("product_id"):
        if {"future_mean_demand", "future_std_demand"} <= set(g.columns):
            m = float(g.future_mean_demand.iloc[0])
            s = float(g.future_std_demand.iloc[0])
        else:
            m = float(g.mean_demand.iloc[0])
            s = float(g.std_demand.iloc[0])
        safety = service_factor * s * math.sqrt(lead_time)
        rop = max(0.0, m * lead_time + safety)
        target = max(0.0, m * (lead_time + review_period) + safety)
        cur = stock.get(str(pid), 0.0)
        if cur < rop:
            flag = "POSSIBLE_STOCKOUT"
        elif cur > excess_threshold * target:
            flag = "POSSIBLE_EXCESS"
        else:
            flag = "OK"
        rows.append(
            {
                "product_id": pid,
                "current_stock": cur,
                "forecast_daily_mean": m,
                "forecast_daily_std": s,
                "reorder_point": math.ceil(rop),
                "order_up_to": math.ceil(target),
                "reorder_quantity": math.ceil(max(0.0, target - cur)),
                "flag": flag,
                "lead_time_days": lead_time,
                "review_period_days": review_period,
                "service_factor": service_factor,
                "excess_threshold": excess_threshold,
            }
        )
    pd.DataFrame(rows).sort_values("product_id").to_csv(out, index=False)


def report(db, fc, rc, out):
    f = pd.read_csv(fc)
    r = pd.read_csv(rc)
    con = sqlite3.connect(db)
    kept = con.execute("select count(*) from transactions").fetchone()[0]
    meta = dict(con.execute("select key,value from metadata").fetchall())
    con.close()
    headers = list(r.columns)
    head = "".join("<th>" + html.escape(h) + "</th>" for h in headers)
    rows = "".join(
        "<tr>" + "".join("<td>" + html.escape(str(v)) + "</td>" for v in x) + "</tr>"
        for x in r.values.tolist()
    )
    if len(f):
        metrics = (
            f[
                [
                    "product_id",
                    "mae",
                    "rmse",
                    "train_end",
                    "test_start",
                    "cutoff",
                    "future_mean_demand",
                    "future_std_demand",
                    "model_params",
                ]
            ]
            .drop_duplicates()
            .to_html(index=False, escape=True)
        )
        split = html.escape(str(f.train_end.iloc[0])) + " / " + html.escape(str(f.test_start.iloc[0]))
        params = html.escape(str(f.model_params.iloc[0]))
    else:
        metrics = "<p>No eligible products.</p>"
        split = "n/a"
        params = html.escape(json.dumps(MODEL_PARAMS))
    flags = ", ".join(sorted(set(r.flag.astype(str)))) if len(r) else "none"
    text = f"""<!doctype html><meta charset="utf-8"><title>Retail forecast report</title>
<h1>Retail Demand and Inventory Report</h1>
<h2>Data quality</h2>
<p>Kept transactions: {html.escape(str(kept))}. Cleaning: {html.escape(meta.get("cleaning", ""))}. Dropped: {html.escape(meta.get("dropped_json", "{}"))}.</p>
<h2>Forecast evaluation metrics</h2>{metrics}
<p>Split dates (train_end / test_start): {split}. Model parameters: {params}.</p>
<h2>Assumptions</h2>
<p>Lead time, review period, service factor, and excess threshold are recorded on each recommendation row. Current stock is an operator input and is not real-time data.</p>
<h2>Product recommendations and warning flags</h2>
<p>Warning categories present: {html.escape(flags)}.</p>
<table><tr>{head}</tr>{rows}</table>"""
    Path(out).write_text(text, encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("fetch")
    a.add_argument("--output", required=True)
    a = sub.add_parser("validate")
    a.add_argument("--input", required=True)
    a = sub.add_parser("prepare")
    a.add_argument("--input", required=True)
    a.add_argument("--db", required=True)
    a = sub.add_parser("forecast")
    a.add_argument("--db", required=True)
    a.add_argument("--output", required=True)
    a = sub.add_parser("recommend")
    a.add_argument("--forecasts", required=True)
    a.add_argument("--output", required=True)
    a.add_argument("--stock-file")
    a.add_argument("--lead-time", type=int, default=DEFAULT_LEAD)
    a.add_argument("--review-period", type=int, default=DEFAULT_REVIEW)
    a.add_argument("--service-factor", type=float, default=DEFAULT_SERVICE)
    a.add_argument("--excess-threshold", type=float, default=DEFAULT_EXCESS)
    a = sub.add_parser("report")
    a.add_argument("--db", required=True)
    a.add_argument("--forecasts", required=True)
    a.add_argument("--recommendations", required=True)
    a.add_argument("--output", required=True)
    x = p.parse_args()
    {
        "fetch": lambda: fetch(x.output),
        "validate": lambda: validate(x.input),
        "prepare": lambda: prepare(x.input, x.db),
        "forecast": lambda: forecast(x.db, x.output),
        "recommend": lambda: recommend(
            x.forecasts,
            x.output,
            x.stock_file,
            x.lead_time,
            x.review_period,
            x.service_factor,
            x.excess_threshold,
        ),
        "report": lambda: report(x.db, x.forecasts, x.recommendations, x.output),
    }[x.cmd]()


if __name__ == "__main__":
    main()
