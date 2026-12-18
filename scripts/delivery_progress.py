"""Validate the decision ledger and count independent, verified checks."""
from pathlib import Path
import re

docs = Path(__file__).resolve().parents[1] / "docs"
ledger = (docs / "DELIVERY_UZ.md").read_text(encoding="utf8")
for prefix, total, group in (("U", 20, "UI scenarios"), ("G", 9, "Release evidence")):
    rows = re.findall(rf"^\| ({prefix}\d+) \| (PASS|OPEN) \| (.+) \|$", ledger, re.M)
    if len(rows) != total or {r[0] for r in rows} != {f"{prefix}{n:02d}" for n in range(1, total+1)}:
        raise SystemExit(f"Invalid or duplicate ledger entry in {group}")
    passed = sum(state == "PASS" for _, state, _ in rows)
    print(f"{group}: {passed}/{total} ({passed/total:.1%}), remaining {total-passed}")
