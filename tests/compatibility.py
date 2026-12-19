import csv
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
seen = set()
with (root / "docs/compatibility.csv").open(encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        assert None not in row and all(row.values()), row
        assert re.fullmatch("[A-Z0-9]{4}", row["code"])
        assert row["revision"] == "unknown" or 0 <= int(row["revision"]) < 256
        key = tuple(row[k] for k in ("code","revision","console","cart","firmware","route","mode","build"))
        assert key not in seen, key
        seen.add(key)
        assert row["boot"] in ("pass","fail","partial","untested")
        assert row["persistence"] in ("pass","fail","untested")
        assert row["boot"]=="pass" or row["persistence"]=="untested"
assert seen
print("PASS",len(seen),"compatibility records")
