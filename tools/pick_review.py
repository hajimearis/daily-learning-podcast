#!/usr/bin/env python3
"""Pick the spaced-review items for a lesson date from the lesson archive (expanding intervals: 1, 3, 7, 14 days).

Usage: python3 tools/pick_review.py 2026-12-24 [--max 4]
Prints a JSON list of {"zh","en","from","gap_days"} ready to paste into the lesson's "review".
The archive is the source of truth because it does not depend on whether the learner graded cards in the page.
Chunks the learner marks 'again' in the cards collection can be added by hand.
"""
import datetime, json, os, sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
date = datetime.date.fromisoformat(sys.argv[1])
cap = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 4
out = []
for gap in (1, 3, 7, 14):
    f = os.path.join(root, "lessons", f"{date - datetime.timedelta(days=gap)}.json")
    if not os.path.exists(f):
        continue
    L = json.load(open(f, encoding="utf-8"))
    for c in L["chunks"]:
        out.append({"zh": c["zh"], "en": c["en"], "from": L["date"], "gap_days": gap})
# one or two items per gap so the oldest interval is not crowded out
picked, per = [], {}
for it in sorted(out, key=lambda x: -x["gap_days"]):
    if per.get(it["gap_days"], 0) < 2:
        picked.append(it); per[it["gap_days"]] = per.get(it["gap_days"], 0) + 1
print(json.dumps(picked[:cap], ensure_ascii=False, indent=1))
