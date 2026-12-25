# Databricks notebook source
# DBTITLE 1,Title
# MAGIC %md
# MAGIC # 01 - Load Bronze: Retail Order Management POC
# MAGIC
# MAGIC Generates the synthetic sample dataset (10 orders, 15 order items, 8 products)
# MAGIC covering every validation scenario, and writes the Bronze Delta tables
# MAGIC `orders_raw`, `order_items_raw`, `products_raw` in `main.poc`.
# MAGIC Rerun-safe: tables are fully overwritten each execution.

# COMMAND ----------

# DBTITLE 1,Sample data + config
CATALOG = "main"
SCHEMA = "poc"

# ---------------------------------------------------------------------------
# Synthetic sample data (Phase 3). Deliberately includes every validation
# scenario required by the POC:
#   101 valid multi-product | 102 unknown product | 103 insufficient stock
#   104 zero quantity       | 105 negative qty    | 101-duplicate
#   106 null customer       | 107 valid large     | 108 valid small
#   None    null order id
# ---------------------------------------------------------------------------
PRODUCTS = [
    {"product_id": 1, "product_name": "Laptop",     "category": "Electronics", "unit_price": 45000, "stock_quantity": 10},
    {"product_id": 2, "product_name": "Phone",      "category": "Electronics", "unit_price": 18000, "stock_quantity": 20},
    {"product_id": 3, "product_name": "Headphones", "category": "Electronics", "unit_price": 2500,  "stock_quantity": 30},
    {"product_id": 4, "product_name": "Keyboard",   "category": "Accessories", "unit_price": 1500,  "stock_quantity": 50},
    {"product_id": 5, "product_name": "Mouse",      "category": "Accessories", "unit_price": 500,   "stock_quantity": 60},
    {"product_id": 6, "product_name": "Monitor",    "category": "Electronics", "unit_price": 12000, "stock_quantity": 15},
    {"product_id": 7, "product_name": "USB Cable",  "category": "Accessories", "unit_price": 300,   "stock_quantity": 100},
    {"product_id": 8, "product_name": "Webcam",     "category": "Electronics", "unit_price": 3500,  "stock_quantity": 25},
]

ORDERS = [
    {"order_id": 101,  "customer_id": 501, "order_date": "2026-12-24"},
    {"order_id": 102,  "customer_id": 502, "order_date": "2026-12-24"},
    {"order_id": 103,  "customer_id": 503, "order_date": "2026-12-24"},
    {"order_id": 104,  "customer_id": 504, "order_date": "2026-12-24"},
    {"order_id": 105,  "customer_id": 505, "order_date": "2026-12-24"},
    {"order_id": 101,  "customer_id": 501, "order_date": "2026-12-24"},   # duplicate of 101
    {"order_id": 106,  "customer_id": None, "order_date": "2026-12-24"},  # null customer
    {"order_id": 107,  "customer_id": 507, "order_date": "2026-12-24"},
    {"order_id": 108,  "customer_id": 508, "order_date": "2026-12-24"},
    {"order_id": None, "customer_id": 509, "order_date": "2026-12-24"},  # null order id
]

ORDER_ITEMS = [
    {"order_id": 101,  "product_id": 4,   "quantity": 1},
    {"order_id": 101,  "product_id": 5,   "quantity": 2},
    {"order_id": 101,  "product_id": 7,   "quantity": 1},
    {"order_id": 102,  "product_id": 999, "quantity": 1},   # unknown product
    {"order_id": 103,  "product_id": 6,   "quantity": 20},  # stock is 15 -> insufficient
    {"order_id": 103,  "product_id": 4,   "quantity": 2},
    {"order_id": 104,  "product_id": 5,   "quantity": 0},   # zero quantity
    {"order_id": 104,  "product_id": 3,   "quantity": 1},
    {"order_id": 105,  "product_id": 3,   "quantity": -2},  # negative quantity
    {"order_id": 106,  "product_id": 7,   "quantity": 2},
    {"order_id": 107,  "product_id": 2,   "quantity": 1},
    {"order_id": 107,  "product_id": 1,   "quantity": 1},
    {"order_id": 108,  "product_id": 7,   "quantity": 3},
    {"order_id": 108,  "product_id": 8,   "quantity": 1},
    {"order_id": None, "product_id": 8,   "quantity": 1},
]

EXPECTED_COUNTS = {"orders": 10, "order_items": 15, "products": 8}

# COMMAND ----------

# DBTITLE 1,Write Bronze Delta tables
from pyspark.sql import types as T

orders_schema = T.StructType([
    T.StructField("order_id", T.IntegerType(), True),
    T.StructField("customer_id", T.IntegerType(), True),
    T.StructField("order_date", T.StringType(), True),
])
items_schema = T.StructType([
    T.StructField("order_id", T.IntegerType(), True),
    T.StructField("product_id", T.IntegerType(), True),
    T.StructField("quantity", T.IntegerType(), True),
])
products_schema = T.StructType([
    T.StructField("product_id", T.IntegerType(), False),
    T.StructField("product_name", T.StringType(), False),
    T.StructField("category", T.StringType(), True),
    T.StructField("unit_price", T.IntegerType(), False),  # int in source data; cast to decimal in Silver
    T.StructField("stock_quantity", T.IntegerType(), False),
])

orders_df = spark.createDataFrame(ORDERS, orders_schema)
items_df = spark.createDataFrame(ORDER_ITEMS, items_schema)
products_df = spark.createDataFrame(PRODUCTS, products_schema)

# Bronze: raw landings, fully overwritten -> deterministic and rerun-safe.
orders_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.orders_raw")
items_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.order_items_raw")
products_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.products_raw")
print("Bronze tables written:", f"{CATALOG}.{SCHEMA}.orders_raw / order_items_raw / products_raw")

# COMMAND ----------

# DBTITLE 1,Validate bronze counts
# Validate record counts against the expected sample dataset.
counts = {
    "orders_raw": spark.table(f"{CATALOG}.{SCHEMA}.orders_raw").count(),
    "order_items_raw": spark.table(f"{CATALOG}.{SCHEMA}.order_items_raw").count(),
    "products_raw": spark.table(f"{CATALOG}.{SCHEMA}.products_raw").count(),
}
assert counts["orders_raw"] == EXPECTED_COUNTS["orders"], f"orders_raw={counts['orders_raw']}"
assert counts["order_items_raw"] == EXPECTED_COUNTS["order_items"], f"order_items_raw={counts['order_items_raw']}"
assert counts["products_raw"] == EXPECTED_COUNTS["products"], f"products_raw={counts['products_raw']}"
print("Bronze load validated:", counts)

# COMMAND ----------

