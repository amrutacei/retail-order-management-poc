# Databricks notebook source
# DBTITLE 1,Title
# MAGIC %md
# MAGIC # 04 - Execute Tests (baseline smoke tests or DARTS artifact)
# MAGIC
# MAGIC Reusable test runner. Parameter **`test_artifact_path`**:
# MAGIC
# MAGIC - **Empty (default)** — runs the application baseline smoke tests from the
# MAGIC   workspace project `tests/` directory.
# MAGIC - **ZIP or directory under `/Volumes/main/poc/test_artifacts/`** — safely
# MAGIC   inspects and extracts approved DARTS-generated test files (extension
# MAGIC   allow-list, no path traversal, size cap), then runs them with pytest.
# MAGIC
# MAGIC Every run parses JUnit XML and persists per-test rows to
# MAGIC `main.poc.test_execution_results`, and copies reports into the
# MAGIC `main.poc.test_artifacts` Volume. Generated shell scripts are never executed.

# COMMAND ----------

# DBTITLE 1,Parameters and constants
import os, shutil, sys, uuid, zipfile
from datetime import datetime, timezone
from pathlib import PurePosixPath

# ---- Job parameter ---------------------------------------------------------
dbutils.widgets.text("test_artifact_path", "", "DARTS artifact path (zip or dir in Volume)")
TEST_ARTIFACT_PATH = dbutils.widgets.get("test_artifact_path").strip()

# ---- Constants --------------------------------------------------------------
CATALOG, SCHEMA, VOLUME_NAME = "main", "poc", "test_artifacts"
VOLUME = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME_NAME}"
PROJECT_DIR = "/Workspace/Users/gamruta@ceiamerica.com/retail-order-management-poc"
SRC_DIR = f"{PROJECT_DIR}/src"
BASELINE_TESTS = f"{PROJECT_DIR}/tests"
RESULTS_TABLE = f"{CATALOG}.{SCHEMA}.test_execution_results"

# Safety limits for external artifacts
ALLOWED_EXTENSIONS = {".py", ".txt", ".json", ".cfg", ".ini", ".md"}
MAX_ARTIFACT_MB = 10
RUN_ID = uuid.uuid4().hex[:12]
RUN_TS = datetime.now(timezone.utc)
WORK = f"/tmp/retail_test_run_{RUN_ID}"          # local scratch (Workspace FS is read-only for pyc)
REPORTS_DIR = f"{WORK}/reports"
os.makedirs(REPORTS_DIR, exist_ok=True)

print(f"Run {RUN_ID} | artifact: {TEST_ARTIFACT_PATH or '(none -> baseline smoke tests)'}")

# COMMAND ----------

# DBTITLE 1,Artifact validation and safe extraction
def validate_artifact_path(path: str) -> str:
    """Only Volume paths inside the project test_artifacts Volume are accepted."""
    if not path.startswith(VOLUME + "/"):
        raise ValueError(
            f"Unsafe artifact path '{path}': must live under {VOLUME}/"
        )
    if not os.path.exists(path):
        raise FileNotFoundError(f"Artifact not found: {path}")
    size_mb = (os.path.getsize(path) if os.path.isfile(path)
               else sum(os.path.getsize(os.path.join(dp, f))
                        for dp, _, fs in os.walk(path) for f in fs)) / (1024 * 1024)
    if size_mb > MAX_ARTIFACT_MB:
        raise ValueError(f"Artifact too large: {size_mb:.1f} MB > {MAX_ARTIFACT_MB} MB")
    return path


def safe_extract_zip(zip_path: str, dest: str) -> list:
    """Extract ONLY approved file types; block absolute paths and traversal."""
    extracted = []
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            p = PurePosixPath(member)
            if p.is_absolute() or ".." in p.parts:
                raise ValueError(f"Blocked unsafe zip member: {member}")
            if os.path.splitext(member)[1].lower() not in ALLOWED_EXTENSIONS:
                print(f"  skipped (disallowed type): {member}")
                continue
            target = os.path.join(dest, *p.parts)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            extracted.append(target)
    return extracted


def prepare_tests():
    """Return (tests_dir, artifact_source_label). Copies tests to local /tmp."""
    if not TEST_ARTIFACT_PATH:
        tests_dir = f"{WORK}/tests_baseline"
        shutil.copytree(BASELINE_TESTS, tests_dir)
        return tests_dir, "baseline"

    validate_artifact_path(TEST_ARTIFACT_PATH)
    tests_dir = f"{WORK}/tests_darts"
    os.makedirs(tests_dir, exist_ok=True)
    if TEST_ARTIFACT_PATH.lower().endswith(".zip"):
        extracted = safe_extract_zip(TEST_ARTIFACT_PATH, tests_dir)
        print(f"Extracted {len(extracted)} approved files from {TEST_ARTIFACT_PATH}")
    elif os.path.isdir(TEST_ARTIFACT_PATH):
        for dp, _, files in os.walk(TEST_ARTIFACT_PATH):
            for f in files:
                if os.path.splitext(f)[1].lower() in ALLOWED_EXTENSIONS:
                    rel = os.path.relpath(os.path.join(dp, f), TEST_ARTIFACT_PATH)
                    if ".." in PurePosixPath(rel).parts:
                        continue
                    tgt = os.path.join(tests_dir, rel)
                    os.makedirs(os.path.dirname(tgt), exist_ok=True)
                    shutil.copy2(os.path.join(dp, f), tgt)
        print(f"Copied approved files from directory {TEST_ARTIFACT_PATH}")
    else:
        raise ValueError("Artifact must be a .zip file or a directory")
    return tests_dir, TEST_ARTIFACT_PATH


TESTS_DIR, ARTIFACT_SOURCE = prepare_tests()
print("Test files ready in", TESTS_DIR)
print(sorted(os.listdir(TESTS_DIR)))

# COMMAND ----------

# DBTITLE 1,Run pytest with JUnit XML
import subprocess

# Application source on the import path; bytecode writing off (Workspace FS limitation).
env = dict(os.environ,
           PYTHONPATH=SRC_DIR + os.pathsep + TESTS_DIR,
           PYTHONDONTWRITEBYTECODE="1")
JUNIT_XML = f"{REPORTS_DIR}/junit.xml"
PYTEST_OUT = f"{REPORTS_DIR}/pytest_output.txt"

cmd = [sys.executable, "-m", "pytest", TESTS_DIR,
       "-v", "--junitxml=" + JUNIT_XML, "-p", "no:cacheprovider"]
proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900)
with open(PYTEST_OUT, "w") as f:
    f.write(proc.stdout + "\n" + proc.stderr)
print(proc.stdout[-4000:])
print("pytest exit code:", proc.returncode)

# COMMAND ----------

# DBTITLE 1,Parse JUnit and persist results
import xml.etree.ElementTree as ET

# ---- Parse JUnit XML into per-test rows ------------------------------------
tree = ET.parse(JUNIT_XML)
results = []
for suite in tree.getroot().iter("testsuite"):
    for tc in suite.iter("testcase"):
        status, message = "passed", None
        if tc.find("failure") is not None:
            status, message = "failed", (tc.find("failure").text or "")[:4000]
        elif tc.find("error") is not None:
            status, message = "error", (tc.find("error").text or "")[:4000]
        elif tc.find("skipped") is not None:
            status, message = "skipped", (tc.find("skipped").get("message") or "")[:4000]
        results.append({
            "test_file": tc.get("classname", ""),
            "test_name": tc.get("name", ""),
            "status": status,
            "message": message,
            "duration_sec": float(tc.get("time", "0") or 0),
        })

counts = {s: sum(1 for r in results if r["status"] == s)
          for s in ("passed", "failed", "error", "skipped")}
print(f"JUnit parsed: {len(results)} tests | {counts}")

# ---- Persist to Unity Catalog Delta table -----------------------------------
from pyspark.sql import types as T

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {RESULTS_TABLE} (
  run_id STRING, executed_at TIMESTAMP, artifact_source STRING,
  test_file STRING, test_name STRING, status STRING,
  message STRING, duration_sec DOUBLE, junit_path STRING
) USING DELTA
""")

rows = spark.createDataFrame([
    {**r,
     "run_id": RUN_ID,
     "executed_at": RUN_TS,
     "artifact_source": ARTIFACT_SOURCE,
     "junit_path": JUNIT_XML}
    for r in results
], T.StructType([
    T.StructField("test_file", T.StringType()),
    T.StructField("test_name", T.StringType()),
    T.StructField("status", T.StringType()),
    T.StructField("message", T.StringType()),
    T.StructField("duration_sec", T.DoubleType()),
    T.StructField("run_id", T.StringType()),
    T.StructField("executed_at", T.TimestampType()),
    T.StructField("artifact_source", T.StringType()),
    T.StructField("junit_path", T.StringType()),
]))
rows.write.mode("append").saveAsTable(RESULTS_TABLE)
print(f"Persisted {len(results)} test rows to {RESULTS_TABLE} (run_id={RUN_ID})")

# COMMAND ----------

# DBTITLE 1,Save reports to Volume + summary
import shutil

# ---- Copy reports into the UC Volume (permanent storage) --------------------
run_dir = f"{VOLUME}/run_{RUN_TS.strftime('%Y%m%d_%H%M%S')}_{RUN_ID}"
os.makedirs(run_dir, exist_ok=True)
shutil.copy2(JUNIT_XML, f"{run_dir}/junit.xml")
shutil.copy2(PYTEST_OUT, f"{run_dir}/pytest_output.txt")
VOLUME_JUNIT = f"{run_dir}/junit.xml"
print("Reports saved to Volume:", run_dir)

# ---- Final summary -----------------------------------------------------------
summary = spark.sql(f"""
SELECT status, count(*) AS tests, round(sum(duration_sec), 3) AS total_sec
FROM {RESULTS_TABLE} WHERE run_id = '{RUN_ID}' GROUP BY status ORDER BY status
""")
display(summary)

failed = counts["failed"] + counts["error"]
print(f"RUN COMPLETE run_id={RUN_ID} artifact={ARTIFACT_SOURCE}")
print(f"passed={counts['passed']} failed={counts['failed']} error={counts['error']} skipped={counts['skipped']}")
print(f"JUnit (Volume copy): {VOLUME_JUNIT}")
if failed:
    print(f"WARNING: {failed} test(s) did not pass - see {RESULTS_TABLE}")