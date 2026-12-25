# Retail Order Management POC

A simple, deterministic retail order-processing application used to
demonstrate an AI-powered Code-to-Test lifecycle: **Databricks Genie Code**
builds the application, **DARTS MCP** generates automated tests from the
repository, and a **Databricks Job** executes the generated tests with
results persisted to Unity Catalog.

## Project layout

```
retail-order-management-poc/
├── src/retail/           # Core business logic (pure Python, stdlib only)
│   ├── pricing.py        # Discount tiers + 18% GST (Decimal, ROUND_HALF_UP)
│   ├── inventory.py      # Stock ledger; never negative; rejected orders untouched
│   ├── data_validation.py# Order validation rules -> issue codes
│   └── order_processor.py# Deterministic batch processor
├── notebooks/            # Databricks pipeline (Bronze -> Silver -> Gold) + test runner
├── tests/                # Baseline pytest suite (application-authored)
├── sample_data/          # Synthetic dataset documentation
├── config/test_config.json
├── requirements.txt
└── README.md
```

## Business rules

### Validation (invalid orders are rejected and recorded separately)
- `order_id` and `customer_id` cannot be null
- `product_id` must exist; quantity must be > 0; stock must be sufficient
- Duplicate `order_id`: first occurrence processed, later ones rejected

### Pricing (all monetary math uses Decimal, 2 places, ROUND_HALF_UP)

| Order subtotal | Discount |
|----------------|----------|
| Below 1,000    | 0%       |
| 1,000–4,999    | 5%       |
| 5,000–9,999    | 10%      |
| 10,000+        | 15%      |

- GST = 18% of the amount **after** discount
- Final amount = Subtotal − Discount + GST

### Inventory
- Checked before accepting an order; deducted only for valid orders;
  never negative; rejected orders have no effect.

## Databricks pipeline

| Notebook | Purpose |
|----------|---------|
| `01_load_bronze`  | Generates the synthetic dataset; writes `orders_raw`, `order_items_raw`, `products_raw` |
| `02_transform_silver` | Validation, discount + GST pricing, inventory deduction, `rejected_orders` |
| `03_create_gold`  | `daily_sales`, `product_performance`, `order_summary`, `inventory_summary` |
| `04_execute_tests` | Runs baseline tests or a DARTS test artifact (zip/dir in the `test_artifacts` Volume); persists JUnit results to `main.poc.test_execution_results` |

Tables live in **`main.poc`**; test artifacts in the
**`main.poc.test_artifacts`** Volume.

## Running the tests locally

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m pytest tests/ -v
```

The suite is pure Python (no Spark) and runs in any environment,
including DARTS-managed sandboxes.
