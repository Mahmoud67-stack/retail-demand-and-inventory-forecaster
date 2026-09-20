# Retail Demand and Inventory Forecaster

A Python 3.12 command-line project that turns retail transaction history into daily product-demand data, time-aware forecasts, inventory-policy calculations, and a self-contained HTML report. The purpose is to support reproducible planning signals while clearly separating historical calculations and operator assumptions from unavailable real-time inventory data.

## Problem

Retail transaction records are not directly reorder decisions. They must be validated, cleaned, aggregated by product and day, converted into forecasting features, evaluated chronologically, and translated into explicit inventory policies. This project provides that local pipeline without presenting forecast output as live stock information.

## Architecture at a glance

The implementation is contained in `retail_forecaster.py` and exposes `fetch`, `validate`, `prepare`, `forecast`, `recommend`, and `report` commands.

- `fetch` calls `fetch_ucirepo(id=352)` and writes the selected UCI Online Retail fields to a local CSV.
- `validate` checks the required transaction columns, numeric fields, and invoice dates.
- `prepare` applies the implemented transaction rules, stores retained rows in SQLite, and creates `daily_demand` with SQL aggregation.
- `forecast` creates calendar, lag, rolling, and prior-observation intermittent-demand features, fits a per-product Scikit-learn `RandomForestRegressor`, evaluates a chronological holdout, and creates recursive forward summary values.
- `recommend` applies lead-time, review-period, service-factor, and excess-threshold assumptions to calculate reorder points, order-up-to quantities, reorder quantities, and warning flags.
- `report` renders data-quality findings, evaluation information, assumptions, recommendations, and warning categories as static HTML. Dataset values inserted into the report are HTML-escaped.

The repository uses Python 3.12, pandas, Scikit-learn, SQLite, pytest, Ruff, Mypy, and HTML. [evidence: pyproject.toml]

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-dev.txt
```

The pinned runtime and development dependencies are listed in `requirements.txt` and `requirements-dev.txt`. [evidence: requirements.txt]

## Local execution

Use a local working directory for raw and generated artifacts. The supplied repository does not contain a `.gitignore` or equivalent ignore configuration, so keeping artifacts outside version control is currently a user responsibility rather than an enforced repository property. [evidence: project-context-pack]

```bash
python retail_forecaster.py fetch --output data/raw.csv
python retail_forecaster.py validate --input data/raw.csv
python retail_forecaster.py prepare --input fixture.csv --db data/retail.sqlite
python retail_forecaster.py forecast --db data/retail.sqlite --output data/forecasts.csv
python retail_forecaster.py recommend \
  --forecasts data/forecasts.csv \
  --output data/recommendations.csv \
  --stock-file stock.csv
python retail_forecaster.py report \
  --db data/retail.sqlite \
  --forecasts data/forecasts.csv \
  --recommendations data/recommendations.csv \
  --output data/report.html
```

The stock file, when supplied, has `product_id,current_stock` columns. Without it, the implementation uses zero for products not present in the stock input. [evidence: retail_forecaster.py]

## Data provenance and cleaning

The automatic source is the UCI Online Retail dataset, acquired through `fetch_ucirepo(id=352)` from the UCI Machine Learning Repository:

<https://archive.ics.uci.edu/dataset/352/online+retail>

The dataset page identifies the license as CC BY 4.0. Use and attribution must follow that page; transaction fields must not be used to infer or publish customer identities. [evidence: project-specification]

The expected transaction fields are `InvoiceNo`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `UnitPrice`, `CustomerID`, and `Country`. Preparation excludes cancelled invoices whose invoice number begins with `C`, missing product identifiers, nonpositive quantities, and nonpositive prices. Invalid dates are rejected by validation before preparation; they are not silently cleaned during a successful preparation run. [evidence: retail_forecaster.py]

Offline tests create synthetic transaction data dynamically and use a mocked or stubbed fetch dependency; the repository snapshot does not include a checked-in transaction fixture. [evidence: tests/test_forecaster.py] [evidence: tests/test_fetch_subprocess.py]

## Verified results

The latest objective gates report that the test suite passed, Ruff passed, Mypy passed, compilation passed, dependency validation passed, documentation was present, secret scanning passed, and placeholder scanning passed. The independent review also found substantial coverage of the stated fetch, preparation, forecasting, recommendation, and report acceptance criteria. [evidence: project-context-pack]

The available pytest evidence reports `4 passed`. [evidence: project-context-pack]

These checks demonstrate exercised behavior on the supplied synthetic tests; they do not establish production forecast accuracy or business impact. The implementation emits per-product MAE and RMSE for its chronological holdout, but no numeric accuracy result is claimed here because no saved dataset-run metrics are supplied. [evidence: tests/test_forecaster.py]

## Limitations and known gaps

- The model is a per-product `RandomForestRegressor` using prior-day lag, seven-day rolling demand, calendar fields, `zero_streak`, and ADI-like prior-history features. Products with fewer than the implemented eligibility history are skipped. [evidence: retail_forecaster.py]
- The holdout is chronological rather than random cross-validation. It is useful for leakage-aware checking but is not evidence of production performance. [evidence: retail_forecaster.py]
- The forward output stores aggregate mean and standard deviation rather than each dated recursive forecast. The standard deviation represents variation across recursive point forecasts, not demonstrated forecast-error or lead-time-demand uncertainty. [evidence: project-context-pack]
- Forecast CSV rows repeat product-level metrics and model metadata across holdout rows, rather than separating prediction, evaluation, forward-forecast, and run-metadata artifacts. [evidence: project-context-pack]
- Validation does not enforce the stated source-size limit and does not reject non-finite numeric values such as infinity. Forecast and recommendation input schemas are not comprehensively validated. [evidence: project-context-pack]
- The database source metadata is a generic source label, and there is no complete run manifest containing every CLI argument and artifact relationship. [evidence: project-context-pack]
- The implementation combines ingestion, validation, persistence, features, modeling, inventory policy, reporting, and CLI control in one module. This is compact but limits maintainability. [evidence: project-context-pack]
- Promotions, assortment changes, lead-time uncertainty, and live stock positions are not modeled. Current stock is an operator input or an explicit zero assumption; it is not real-time inventory. [evidence: retail_forecaster.py]
- No `.gitignore` or equivalent ignore configuration is present, so the security requirement to enforce ignored raw and generated artifacts is not met by the repository evidence. [evidence: project-context-pack]
- The reproducibility requirement for a checked-in synthetic fixture is not met; tests generate their fixture data at runtime. [evidence: project-context-pack]

## Future work

Future improvements should be implemented before claiming stronger reproducibility or operational readiness: add repository-enforced artifact ignores, add a checked-in offline fixture, persist a complete run manifest, reject non-finite values and enforce input-size limits, validate forecast and recommendation schemas, separate forecast artifact types, and persist dated forward predictions. A later modeling iteration should also evaluate uncertainty using forecast errors or lead-time demand rather than treating recursive point-forecast variation as a statistical error estimate. [evidence: project-context-pack]

## Test commands

```bash
python -m pytest -q
python -m ruff check . --exclude .factory
python -m mypy --exclude '^\.factory/' .
```

The documented offline tests do not require an external service, Rust, Node.js, or another non-Python runtime. [evidence: project-specification] 