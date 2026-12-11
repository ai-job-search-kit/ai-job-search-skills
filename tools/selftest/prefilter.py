#!/usr/bin/env python3
"""Batch pre-filter: run the rule engine (no LLM) over a folder of saved postings and label each one.

  python3 prefilter.py --resume my-resume.pdf --postings postings/ [--facts facts.json]

For every *.txt / *.html / *.json posting it prints the predicted score, the number of distinct HARD
GAPS (concepts your facts file marks as 'gap' that a must-have names and your resume doesn't cover),
and a label:
  DROP     3+ hard gaps, or predicted score < 45
  APPLY    predicted score >= 55 and at most 1 hard gap
  STRETCH  everything else: apply only if the role is a priority for you
The thresholds are a starting point. Tune them against your own outcomes (see the outcome-tracking skill).
"""
import argparse, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import selftest as S


def analyze(info, text):
    reqs = S.parse_requirements(text)
    rr, base = S.rule_screen(info, reqs)
    flags, roles, disc = S.overclaim_checks(info, text)
    p_iss, _ = S.parse_issues(info)
    penalty = (min(15, 5 * sum(1 for f in flags if f[0] == "HIGH"))
               + min(6, 2 * sum(1 for f in flags if f[0] == "MED"))
               + min(9, 3 * sum(1 for i in p_iss if i[0] in ("HIGH", "MED"))))
    score = max(0, base - penalty)
    hard = {}
    for x in rr["must"]:
        for c in x["concepts"]:
            if S.CONCEPTS[c]["status"] == "gap" and x["score"] < 0.5:
                hard.setdefault(c, x["req"][:90])
    return score, hard


def classify(score, hard_gaps):
    if hard_gaps >= 3 or score < 45:
        return "DROP"
    if score >= 55 and hard_gaps <= 1:
        return "APPLY"
    return "STRETCH"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--resume", required=True)
    ap.add_argument("--postings", required=True, help="folder of saved postings")
    ap.add_argument("--facts")
    a = ap.parse_args()
    info = S.extract_resume(a.resume)
    rows = []
    for path in sorted(glob.glob(os.path.join(a.postings, "*"))):
        if not path.lower().endswith((".txt", ".html", ".json")):
            continue
        text, _meta = S.load_posting(path)
        score, hard = analyze(info, text)
        rows.append((os.path.basename(path), score, len(hard), classify(score, len(hard)), sorted(hard)))
    for name, score, n, label, concepts in sorted(rows, key=lambda r: -r[1]):
        print(f"{name:32s} {score:5.1f}  hard gaps {n}  {label:8s} {concepts}")


if __name__ == "__main__":
    main()
