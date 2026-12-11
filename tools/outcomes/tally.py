#!/usr/bin/env python3
"""Tally job-application outcomes from applications-tracker.csv.

  python3 tally.py [path/to/applications-tracker.csv]

Prints: counts by stage, then response rates (any reply beyond 'received'/'rejected-without-contact',
i.e. recruiter contact, screen, interviews, or offer) by source, role type, and resume version.
Flags any group with 20+ applications and zero responses. Says so when the sample is small.
Columns used: source, role_type, resume_version, status (see templates/applications-tracker.csv).
"""
import csv, sys
from collections import Counter, defaultdict

STAGES = ["applied", "received", "recruiter contact", "screen", "first round", "later rounds",
          "final round", "offer", "rejected", "withdrawn"]
RESPONSE = {"recruiter contact", "screen", "first round", "later rounds", "final round", "offer"}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "applications-tracker.csv"
    with open(path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("company") or "").strip()]
    if not rows:
        print("No applications logged yet.")
        return
    print(f"Applications logged: {len(rows)}")
    by_stage = Counter((r.get("status") or "applied").strip().lower() for r in rows)
    print("\nBy stage")
    for s in STAGES + sorted(set(by_stage) - set(STAGES)):
        if by_stage.get(s):
            print(f"  {s:18s} {by_stage[s]}")
    for key in ("source", "role_type", "resume_version"):
        groups = defaultdict(lambda: [0, 0])
        for r in rows:
            g = (r.get(key) or "unknown").strip() or "unknown"
            groups[g][0] += 1
            if (r.get("status") or "").strip().lower() in RESPONSE:
                groups[g][1] += 1
        print(f"\nResponse rate by {key}")
        for g, (n, resp) in sorted(groups.items(), key=lambda kv: -kv[1][0]):
            note = "  <- 20+ applications and no responses: rethink this" if n >= 20 and resp == 0 else ""
            print(f"  {g:24s} {resp}/{n} ({100 * resp / n:.0f}%){note}")
    if len(rows) < 20:
        print("\nNote: fewer than 20 applications. Treat these rates as anecdotes, not conclusions.")


if __name__ == "__main__":
    main()
