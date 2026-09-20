# CV notes

## Portfolio summary

Built a local retail-demand forecasting and inventory-planning pipeline that connects transaction validation, SQL aggregation, time-aware feature engineering, Scikit-learn regression, deterministic reorder policy calculations, and static HTML reporting. The implementation is deliberately described as a planning-signal prototype rather than a production inventory system. [evidence: project-specification]

## Truthful role evidence

### Forecasting engineer

- Implemented per-product regression forecasting over calendar, lag, rolling, zero-streak, and ADI-like prior-history features.
- Used a chronological holdout and recursive forward predictions instead of random splitting or claims of production accuracy.
- Exposed split dates, product identifiers, MAE/RMSE fields, model parameters, features, and cutoff values in forecast output. [evidence: retail_forecaster.py]

### Operations research or inventory planning analyst

- Translated forward demand summaries and explicit lead-time, review-period, service-factor, current-stock, and excess-threshold assumptions into reorder points, order-up-to quantities, reorder quantities, and warning flags.
- Kept calculated policy results separate from live stock claims: current stock is operator-supplied or defaults to zero. [evidence: retail_forecaster.py]

### Data quality engineer

- Validated the required transaction schema and numeric/date fields.
- Tested handling for cancelled invoices, missing product identifiers, nonpositive quantities, and invalid prices.
- Persisted cleaning metadata and daily demand in SQLite for inspection. [evidence: tests/test_forecaster.py] [evidence: retail_forecaster.py]

### Reporting and pipeline engineer

- Implemented a CLI covering fetch, validate, prepare, forecast, recommend, and report.
- Generated self-contained HTML with data-quality findings, forecast evaluation information, assumptions, recommendations, and warning categories.
- Escaped report values before inserting them into HTML. [evidence: retail_forecaster.py]

## Verified engineering evidence

The latest objective evidence reports passing pytest, Ruff, Mypy, compilation, dependency validation, documentation, secret scanning, and placeholder scanning gates. It also reports that the independent review found substantial coverage of the stated acceptance criteria. [evidence: project-context-pack]

The available pytest result is `4 passed`. [evidence: project-context-pack]

These results verify exercised repository behavior and quality gates; they do not prove production forecast accuracy, inventory availability, business savings, or operational impact. No such impact claim is made. [evidence: project-context-pack]

## Skills demonstrated

- Time-series forecasting with leakage-aware chronological evaluation.
- Feature engineering with lag, rolling, calendar, zero-streak, and intermittent-demand indicators.
- Scikit-learn regression using a documented per-product model.
- SQL aggregation over SQLite transaction data.
- Inventory reorder-point and order-up-to policy mathematics.
- Schema and data-quality validation.
- Deterministic command-line orchestration and static HTML generation.
- Evidence-based communication of assumptions and limitations. [evidence: project-specification] [evidence: retail_forecaster.py]

## Interview talking points

- **Why chronological evaluation?** Demand is temporal, so the implementation keeps training observations before the holdout and constructs lag and rolling features from prior observations.
- **Why make inventory assumptions explicit?** The transaction data describes historical demand, not current stock, supplier lead times, or real-time replenishment state. The recommendation output therefore records policy inputs and labels flags as possible conditions rather than confirmed stock events.
- **What does the safety-stock variation mean?** It is variation across recursive point forecasts. It is a deterministic planning input, not a demonstrated forecast-error or lead-time-demand uncertainty estimate.
- **What is auditable?** The pipeline records SQLite cleaning metadata and forecast fields such as product, dates, metrics, model parameters, features, and cutoff; the HTML report exposes the principal findings and recommendations.
- **What would you improve next?** Add a checked-in fixture, repository-enforced artifact ignores, a complete run manifest, stronger schema and finite-value validation, separated forecast artifact types, dated forward predictions, and uncertainty based on forecast errors or lead-time demand. [evidence: project-context-pack]

## Challenges and trade-offs

- The single-module design keeps the CLI compact but combines many responsibilities and limits maintainability.
- SQL plus SQLite makes the product-day aggregation explicit and inspectable, while pandas and Scikit-learn keep feature and model work local and familiar.
- A chronological holdout is more appropriate for temporal ordering than random cross-validation, but it does not characterize performance across multiple historical cutoffs.
- Static HTML avoids a web-server dependency and is easy to share locally, but it is less interactive and has no live inventory connection.
- Deterministic policy formulas are transparent and testable, but they are not an optimized replenishment system.
- Offline tests use dynamically generated synthetic records. The repository does not currently include the checked-in fixture required by the project specification. [evidence: project-context-pack]

## Known limitations to disclose

The current implementation does not enforce the stated input-size limit, rejects missing or unparseable dates before preparation rather than recording them as a cleaning outcome, and accepts non-finite numeric values. It lacks comprehensive forecast/recommendation schema validation, a complete run manifest, artifact-linked source provenance, repository-enforced ignored directories, separated forecast artifact types, and dated forward predictions. [evidence: project-context-pack]

The model does not observe promotions, assortment changes, lead-time uncertainty, or live stock positions. The forward standard deviation is not a calibrated uncertainty estimate. [evidence: project-context-pack]

## Description options

1. “A Python and SQLite retail-demand pipeline that converts transaction history into leakage-aware product forecasts, explicit reorder policies, warning flags, and self-contained HTML reports.”
2. “An evidence-oriented inventory planning prototype combining SQL demand aggregation, Scikit-learn forecasting, deterministic reorder mathematics, and data-quality reporting.”
3. “A locally executable retail forecaster that distinguishes historical demand signals and operator assumptions from unavailable real-time inventory data.”

## Resume bullet options

- Built a Python CLI that validates retail transactions, aggregates product-day demand in SQLite, engineers prior-observation features, and produces per-product Scikit-learn forecasts with chronological holdout fields.
- Implemented transparent reorder-point, order-up-to, reorder-quantity, and possible stockout/excess calculations from explicit inventory-policy assumptions.
- Generated a self-contained HTML report covering data quality, forecast evaluation information, assumptions, recommendations, and warning categories with escaped dataset values.
- Added offline pytest coverage for fetch behavior, schema rejection, cleaning rules, SQL tables and totals, chronological features, recommendation formulas, warning flags, and report sections. [evidence: tests/test_forecaster.py] [evidence: tests/test_fetch_subprocess.py]

These bullets intentionally avoid claims about production accuracy, business impact, live stock integration, or optimization because the supplied evidence does not support those claims.