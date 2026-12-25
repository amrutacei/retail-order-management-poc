# Databricks notebook source
# DBTITLE 1,Title
# MAGIC %md
# MAGIC # 03 - Create Gold: daily sales, product performance, order summary, inventory
# MAGIC
# MAGIC Builds the four Gold aggregation tables from Silver. Rejected orders are
# MAGIC structurally excluded: Silver `orders` only contains valid orders.
# MAGIC Rerun-safe: all Gold tables are overwritten each execution.

# COMMAND ----------

# DBTITLE 1,Build Gold tables
from pyspark.sql import functions as F, types as T

CATALOG = "main"
SCHEMA = "poc"

orders_s = spark.table(f"{CATALOG}.{SCHEMA}.orders")
items_s = spark.table(f"{CATALOG}.{SCHEMA}.order_items")
products_s = spark.table(f"{CATALOG}.{SCHEMA}.products")

# ---- daily_sales ----------------------------------------------------------
daily_sales = (
    orders_s
    .groupBy("order_date")
    .agg(
        F.count("order_id").alias("order_count"),
        F.sum("subtotal").alias("total_subtotal"),
        F.sum("discount").alias("total_discount"),
        F.sum("gst").alias("total_gst"),
        F.sum("final_amount").alias("total_final_amount"),
    )
)

# ---- product_performance --------------------------------------------------
product_performance = (
    items_s
    .groupBy("product_id")
    .agg(
        F.sum("quantity").alias("units_sold"),
        F.sum("line_total").alias("gross_revenue"),
        F.countDistinct("order_id").alias("order_count"),
    )
    .join(products_s.select("product_id", "product_name", "category"), "product_id", "left")
    .select("product_id", "product_name", "category", "units_sold", "gross_revenue", "order_count")
)

# ---- order_summary --------------------------------------------------------
order_summary = orders_s.select(
    "order_id", "customer_id", "order_date", "item_count",
    "subtotal", "discount", "gst", "final_amount",
)

# ---- inventory_summary: stock_before - valid sold; never negative ---------
sold = items_s.groupBy("product_id").agg(F.sum("quantity").alias("units_sold"))
inventory_summary = (
    products_s
    .join(sold, "product_id", "left")
    .withColumn("units_sold", F.coalesce(F.col("units_sold"), F.lit(0)))
    .withColumn("stock_before", F.col("stock_quantity"))
    .withColumn("stock_remaining", F.greatest(F.col("stock_quantity") - F.col("units_sold"), F.lit(0)))
    .select("product_id", "product_name", "stock_before", "units_sold", "stock_remaining")
)

# ---- Persist Gold tables ---------------------------------------------------
daily_sales.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.daily_sales")
product_performance.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.product_performance")
order_summary.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.order_summary")
inventory_summary.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.inventory_summary")
print("Gold tables written: daily_sales / product_performance / order_summary / inventory_summary")

display(inventory_summary)

# COMMAND ----------

# DBTITLE 1,Validate Gold ground truth
# ---- Assertions against the verified ground truth -------------------------
from pyspark.sql import functions as F

daily = spark.table(f"{CATALOG}.{SCHEMA}.daily_sales").collect()[0]
assert daily["order_count"] == 3, f"order_count={daily['order_count']}, expected 3 (rejected orders excluded)"
assert str(daily["total_final_amount"]) == "71260.20", f"total={daily['total_final_amount']}"
assert str(daily["total_subtotal"]) == "70200.00" and str(daily["total_discount"]) == "9810.00"

inv = {r["product_id"]: r["stock_remaining"] for r in spark.table(f"{CATALOG}.{SCHEMA}.inventory_summary").collect()}
expected_inv = {1: 9, 2: 19, 3: 30, 4: 49, 5: 58, 6: 15, 7: 96, 8: 24}
assert inv == expected_inv, f"inventory mismatch: {inv}"
assert all(v >= 0 for v in inv.values()), "negative inventory detected"

pp = {r["product_id"]: r["units_sold"] for r in spark.table(f"{CATALOG}.{SCHEMA}.product_performance").collect()}
assert pp == {1: 1, 2: 1, 4: 1, 5: 2, 7: 4, 8: 1}, f"product performance mismatch: {pp}"

osum = spark.table(f"{CATALOG}.{SCHEMA}.order_summary")
assert osum.count() == 3, "order_summary must contain only valid orders"

print("Gold validation passed: daily_sales=71260.20 across 3 orders; inventory reconciliation exact.")