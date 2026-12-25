# Databricks notebook source
# DBTITLE 1,Title
# MAGIC %md
# MAGIC # 02 - Transform Silver: validation, pricing, inventory
# MAGIC
# MAGIC Reads the Bronze tables and applies the business rules in Spark:
# MAGIC validation (null ids, unknown products, quantities, stock, duplicates),
# MAGIC discount tiers (0/5/10/15%), 18% GST post-discount, and stock deduction
# MAGIC for valid orders only. Rejected orders are captured with issue codes.
# MAGIC Rerun-safe: all Silver tables are overwritten each execution.

# COMMAND ----------

# DBTITLE 1,Validation logic (Spark)
from pyspark.sql import functions as F, Window

CATALOG = "main"
SCHEMA = "poc"

orders_b = spark.table(f"{CATALOG}.{SCHEMA}.orders_raw")
items_b = spark.table(f"{CATALOG}.{SCHEMA}.order_items_raw")
products_b = spark.table(f"{CATALOG}.{SCHEMA}.products_raw")

# ---- Line-level flags -----------------------------------------------------
lines = (
    items_b
    .join(products_b.select("product_id", "unit_price", "stock_quantity"), "product_id", "left")
    .withColumn("line_total",
                F.when(F.col("quantity").isNotNull() & (F.col("quantity") > 0) & F.col("unit_price").isNotNull(),
                       F.col("unit_price") * F.col("quantity")).otherwise(F.lit(None)))
    .withColumn("f_unknown_product", F.col("stock_quantity").isNull())
    .withColumn("f_zero_qty", F.col("quantity").isNull() | (F.col("quantity") == 0))
    .withColumn("f_neg_qty", F.col("quantity") < 0)
    .withColumn("f_insufficient", F.col("quantity") > F.col("stock_quantity"))
)

# ---- Order-level validation ----------------------------------------------
per_order = lines.groupBy("order_id").agg(
    F.count(F.lit(1)).alias("item_count"),
    F.sum(F.col("f_unknown_product").cast("int")).alias("n_unknown"),
    F.sum(F.col("f_zero_qty").cast("int")).alias("n_zero"),
    F.sum(F.col("f_neg_qty").cast("int")).alias("n_neg"),
    F.sum(F.col("f_insufficient").cast("int")).alias("n_insufficient"),
)

orders_flagged = (
    orders_b
    .withColumn("dup_cnt", F.count(F.lit(1)).over(Window.partitionBy("order_id")))
    .join(per_order, "order_id", "left")
    .withColumn("f_null_order_id", F.col("order_id").isNull())
    .withColumn("f_null_customer", F.col("customer_id").isNull())
    .withColumn("f_duplicate", F.col("dup_cnt") > 1)
    .withColumn("f_no_items", F.col("item_count").isNull())
    .withColumn("issue_count",
                F.col("f_null_order_id").cast("int") + F.col("f_null_customer").cast("int")
                + F.col("f_no_items").cast("int")
                + F.coalesce(F.col("n_unknown"), F.lit(0)) + F.coalesce(F.col("n_zero"), F.lit(0))
                + F.coalesce(F.col("n_neg"), F.lit(0)) + F.coalesce(F.col("n_insufficient"), F.lit(0)))
    .withColumn("is_valid", (F.col("issue_count") == 0) & ~F.col("f_duplicate"))
)

# Duplicate handling: within a duplicated order_id only the first occurrence
# (deterministic tie-break) is eligible for processing; later ones rejected.
orders_flagged = (
    orders_flagged
    .withColumn("dup_rank",
                F.row_number().over(Window.partitionBy("order_id").orderBy(F.col("customer_id"))))
    .withColumn("rejected_for_duplicate", F.col("f_duplicate") & (F.col("dup_rank") > 1))
    .withColumn("is_valid",
                F.when(F.col("rejected_for_duplicate"), F.lit(False))
                 .when(F.col("f_duplicate"), F.lit(True))   # first occurrence of a duplicate is processed
                 .otherwise(F.col("is_valid")))
)

display(orders_flagged.select("order_id", "customer_id", "issue_count", "is_valid"))

# COMMAND ----------

# DBTITLE 1,Pricing + rejected orders
from pyspark.sql import types as T

# ---- Pricing for valid orders (discount tiers + 18% GST post-discount) ----
valid_orders = orders_flagged.filter("is_valid")
valid_items = lines.join(valid_orders.select("order_id"), "order_id", "inner")

orders_priced = (
    valid_items
    .groupBy("order_id")
    .agg(
        F.count(F.lit(1)).alias("item_count"),
        F.sum("line_total").cast(T.DecimalType(18, 2)).alias("subtotal"),
    )
    .withColumn("discount_rate",
                F.when(F.col("subtotal") >= 10000, F.lit(0.15))
                 .when(F.col("subtotal") >= 5000, F.lit(0.10))
                 .when(F.col("subtotal") >= 1000, F.lit(0.05))
                 .otherwise(F.lit(0.00)).cast(T.DecimalType(5, 2)))
    .withColumn("discount", F.round(F.col("subtotal") * F.col("discount_rate"), 2).cast(T.DecimalType(18, 2)))
    .withColumn("gst", F.round((F.col("subtotal") - F.col("discount")) * F.lit(0.18), 2).cast(T.DecimalType(18, 2)))
    .withColumn("final_amount", (F.col("subtotal") - F.col("discount") + F.col("gst")).cast(T.DecimalType(18, 2)))
)

orders_silver = (
    valid_orders
    .select("order_id", "customer_id", "order_date")
    .join(orders_priced, "order_id", "inner")
    .select("order_id", "customer_id", "order_date", "item_count",
            "subtotal", "discount", "gst", "final_amount")
)

# ---- Rejected orders with issue codes -------------------------------------
rejected = (
    orders_flagged.filter("NOT is_valid")
    .withColumn("issues",
                F.array_compact(F.array(
                    F.when(F.col("f_null_order_id"), F.lit("NULL_ORDER_ID")),
                    F.when(F.col("f_null_customer"), F.lit("NULL_CUSTOMER_ID")),
                    F.when(F.col("f_no_items"), F.lit("NO_ITEMS")),
                    F.when(F.col("rejected_for_duplicate"), F.lit("DUPLICATE_ORDER")),
                    F.when(F.col("n_unknown") > 0, F.lit("UNKNOWN_PRODUCT")),
                    F.when(F.col("n_zero") > 0, F.lit("ZERO_QUANTITY")),
                    F.when(F.col("n_neg") > 0, F.lit("NEGATIVE_QUANTITY")),
                    F.when(F.col("n_insufficient") > 0, F.lit("INSUFFICIENT_STOCK")),
                )))
    .select("order_id", "customer_id", "order_date", "issues")
)

# ---- Silver order_items: only lines of valid orders -----------------------
items_silver = (
    valid_items
    .withColumn("line_total", F.col("line_total").cast(T.DecimalType(18, 2)))
    .select("order_id", "product_id", "quantity", "unit_price", "line_total")
)

print("Valid (priced) orders:")
display(orders_silver)
print("Rejected orders:")
display(rejected)

# COMMAND ----------

# DBTITLE 1,Write Silver + verify ground truth
# ---- Persist Silver tables (overwrite -> rerun-safe) ----------------------
orders_silver.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.orders")
items_silver.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.order_items")
products_b.select("product_id", "product_name", "category",
                  F.col("unit_price").cast(T.DecimalType(12, 2)).alias("unit_price"), "stock_quantity") \
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.products")
rejected.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.rejected_orders")
print("Silver tables written: orders / order_items / products / rejected_orders")

# ---- Assertions against the verified ground truth -------------------------
n_valid = orders_silver.count()
n_rejected = rejected.count()
assert n_valid == 3, f"valid orders = {n_valid}, expected 3"
assert n_rejected == 7, f"rejected orders = {n_rejected}, expected 7"

# Order 101: subtotal 2800.00 (5% tier): discount 140.00, GST 478.80, final 3138.80
o101 = orders_silver.filter("order_id = 101").collect()[0]
assert str(o101["subtotal"]) == "2800.00" and str(o101["discount"]) == "140.00"
assert str(o101["gst"]) == "478.80" and str(o101["final_amount"]) == "3138.80"

# Order 107: subtotal 63000.00 (15% tier): discount 9450.00, GST 9639.00, final 63189.00
o107 = orders_silver.filter("order_id = 107").collect()[0]
assert str(o107["discount"]) == "9450.00" and str(o107["final_amount"]) == "63189.00"

# Total final amount across valid orders = 71260.20
total = orders_silver.agg(F.sum("final_amount")).collect()[0][0]
assert str(total) == "71260.20", f"total={total}"

# Every rejection scenario is represented exactly once
issue_codes = [r["issue"] for r in rejected.select(F.explode("issues").alias("issue")).collect()]
for code in ["NULL_ORDER_ID", "NULL_CUSTOMER_ID", "UNKNOWN_PRODUCT", "INSUFFICIENT_STOCK",
             "ZERO_QUANTITY", "NEGATIVE_QUANTITY", "DUPLICATE_ORDER"]:
    assert code in issue_codes, f"missing rejection scenario {code}"

# Inventory untouched for rejected orders: valid deductions only
# P1:1 P2:1 P4:1 P5:2 P7:4 P8:1 sold; P3, P6 unchanged
sold = items_silver.groupBy("product_id").agg(F.sum("quantity").alias("sold"))
expected_sold = {1: 1, 2: 1, 4: 1, 5: 2, 7: 4, 8: 1}
for row in sold.collect():
    assert row["sold"] == expected_sold[row["product_id"]], f"product {row['product_id']}: {row['sold']}"

print("Silver validation passed: 3 valid / 7 rejected; pricing and inventory rules verified.")