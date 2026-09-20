# Architecture

## Scope and module boundary

The repository is a compact Python 3.12 implementation centered on `retail_forecaster.py`. That single module contains ingestion, validation, SQLite persistence, feature engineering, forecasting, inventory-policy calculations, HTML rendering, and CLI dispatch. [evidence: retail_forecaster.py]

This compact boundary reduces setup overhead and makes the complete flow locally executable. The trade-off is that unrelated concerns are coupled; the independent review identifies maintainability as a weakness for a professional project of this scope. [evidence: project-context-pack]

## Components and data flow

```text
UCI Online Retail
        |
        v
fetch_ucirepo(id=352) -> raw CSV -> validate
                                      |
                                      v
                              prepare / Python cleaning
                                      |
                                      v
                         SQLite transactions table
                                      |
                                      v
                     SQL daily_demand aggregation
                                      |
                                      v
                calendar grid + prior-observation features
                                      |
                                      v
                 per-product Scikit-learn regression
                         /                    \
                        /                      \
       chronological holdout metrics       recursive forward summaries
                                                   |
                                                   v
                                     inventory recommendations + flags
                                                   |
                                                   v
                                      static self-contained HTML report
```

The fetch path selects the expected transaction columns and validates the fetched frame before replacing the temporary CSV with the requested output. The preparation path stores retained transactions and creates `daily_demand` using SQL grouping by product and calendar day. [evidence: retail_forecaster.py]

## Control flow

The CLI uses subcommands:

1. `fetch` obtains the dataset through the specified `ucimlrepo` API.
2. `validate` checks required columns, numeric conversion, and parseable invoice dates.
3. `prepare` validates the input, applies cleaning rules, writes SQLite tables, and stores source, cleaning, drop-count, and retained-row metadata.
4. `forecast` reads daily demand ordered by product and day, creates a complete calendar grid, builds lag and rolling features from prior observations, fits a model for each eligible product, evaluates the chronological holdout, fits again on all observed days, and writes forecast and feature CSVs.
5. `recommend` reads forecast output and optional stock input, applies the policy formula, rounds quantities upward, clips calculated quantities at zero, and assigns `POSSIBLE_STOCKOUT`, `POSSIBLE_EXCESS`, or `OK`.
6. `report` reads SQLite metadata and the two CSV inputs, escapes values, and writes HTML without a web server or external resources. [evidence: retail_forecaster.py]

## Feature and modeling decisions

Daily demand is represented as positive retained quantity aggregated by product and date. Missing calendar dates within a product's observed range are filled with zero demand. Lag, rolling demand, `zero_streak`, and ADI-like features use prior observations; the implementation asserts that the training end precedes the test start. The forecast model is a per-product `RandomForestRegressor` with the parameters stored in the source, and recursive forward predictions use the model's own prior predictions as history. [evidence: retail_forecaster.py]

The design favors a chronological holdout over random splitting because the task is temporal and future-row leakage must be avoided. It does not provide cross-validation or production-accuracy evidence. [evidence: retail_forecaster.py] [evidence: project-context-pack]

The forward standard deviation is the variation of recursive point predictions. It is used deterministically in the policy calculation, but it is not demonstrated forecast-error or lead-time-demand uncertainty. [evidence: project-context-pack]

## Inventory policy

For each eligible product, the implementation calculates safety stock as service factor multiplied by forward standard deviation and the square root of lead time. It then calculates:

- reorder point = forecast daily mean × lead time + safety stock;
- order-up-to quantity = forecast daily mean × (lead time + review period) + safety stock;
- reorder quantity = the nonnegative difference between order-up-to quantity and current stock, rounded upward.

The current-stock value comes from the operator's stock file or defaults to zero. A stock level below the reorder point receives `POSSIBLE_STOCKOUT`; a stock level above the excess threshold multiplied by order-up-to quantity receives `POSSIBLE_EXCESS`; otherwise the result is `OK`. [evidence: retail_forecaster.py]

The implementation's source defaults are lead time `7`, review period `7`, service factor `1.65`, excess threshold `2.0`, and recursive horizon `28`. [evidence: retail_forecaster.py]

## Security and data handling

The report applies `html.escape` to headers and values. The fetch path does not expose a listener or execute dataset-provided code. However, the repository snapshot has no `.gitignore` or equivalent ignore configuration, so protection against committing raw and generated artifacts is not enforced. Validation also does not reject non-finite numeric values or enforce the stated source-size limit. [evidence: retail_forecaster.py] [evidence: project-context-pack]

Invalid dates are rejected during validation, even though the database metadata describes invalid dates as removed. This difference should be resolved in a future implementation rather than documented as successful preparation behavior. [evidence: retail_forecaster.py] [evidence: project-context-pack]

## Reproducibility and artifact design

Pinned dependencies and deterministic model parameters support repeatable local execution. Offline tests generate synthetic records dynamically and do not require network access. The database stores generic source and cleaning metadata, while forecast rows include split dates, model parameters, feature names, and cutoff information. [evidence: requirements.txt] [evidence: retail_forecaster.py]

The review found that no checked-in fixture exists, no complete run manifest records all CLI arguments and artifact relationships, and the forecast CSV repeats product-level information across holdout rows. Individual dated forward predictions are also not persisted. These are known reproducibility and auditability gaps. [evidence: project-context-pack]

## Alternatives and trade-offs

- **One module versus separate packages:** one module is straightforward to execute and inspect, but separates concerns poorly and limits maintainability. Splitting ingestion, storage, features, modeling, policy, reporting, and CLI layers would improve ownership boundaries at the cost of more packaging and interface surface.
- **SQLite and SQL aggregation versus only pandas:** SQLite provides a local relational artifact and makes the product-day aggregation explicit. A pandas-only path would be shorter, but would not demonstrate the requested SQL-backed preparation boundary.
- **Random forest versus a more specialized time-series model:** the implemented Scikit-learn regressor handles engineered tabular features and keeps dependencies modest. It does not model promotions, assortment changes, lead-time uncertainty, or calibrated forecast uncertainty.
- **Chronological holdout versus random cross-validation:** chronological evaluation better reflects temporal ordering and leakage risks. It provides less information about variation across multiple historical cutoffs.
- **Static HTML versus a web service:** a self-contained report is easy to open locally and has no listener or service dependency. It is less interactive and does not provide live inventory integration.
- **Deterministic policy flags versus optimization:** explicit formulas make assumptions visible and testable. They are policy calculations, not proof of stock availability or an optimized replenishment plan.

## Known implementation limitations

The review identifies incomplete artifact schema validation, repeated product-level forecast metadata, aggregate-only forward forecasts, generic rather than artifact-linked source provenance, absent complete run metadata, non-finite numeric acceptance, absent size enforcement, missing checked-in fixture, and absent repository-enforced artifact ignores. These limitations are part of the current architecture and should not be presented as completed capabilities. [evidence: project-context-pack]