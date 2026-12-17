#!/usr/bin/env python3
"""Running tally of job-application outcomes from an applications tracker CSV.

  python3 tally.py [path/to/applications-tracker.csv]
  python3 tally.py <tracker>.csv --today 2026-12-16
  python3 tally.py <tracker>.csv --no-write          # print only, do not write tally.md
  python3 tally.py <tracker>.csv --write-ghosted     # persist Ghosted into the CSV (backs it up first)

Prints and writes (tally.md beside the tracker):
  - headline: total, response rate, interview rate, offers, active pipelines, awaiting response
  - counts by stage
  - this week vs last week (by date_applied, weeks start Monday)
  - breakdowns by role type, source, and resume version
  - active pipelines (past Applied, not closed)
Flags any group with 20+ applications and zero responses. Says so when the sample is small.

Ghosted is applied in memory every run: any row still at status "applied" whose date_applied
is 30+ days ago. The CSV is only changed with --write-ghosted.

Columns used (see templates/applications-tracker.csv): date_applied, company, role, source,
role_type, resume_version, status, status_date, screen_date, round1_date, later_rounds_date,
offer_date, offer_amount, next_action. Read-only on email: this script never touches a mailbox.
"""
import argparse, collections, csv, datetime as dt, os, shutil, sys

STAGES = ["Applied", "Received", "Recruiter Contact", "Screen", "First Round", "Later Rounds",
          "Final Round", "Offer", "Accepted", "Rejected", "Withdrawn", "Ghosted"]
CLOSED = {"Rejected", "Withdrawn", "Ghosted"}
INTERVIEW_DATES = ("screen_date", "round1_date", "later_rounds_date", "round1_later_date",
                   "round2_date", "final_round_date", "offer_date")
INTERVIEW_STAGES = {"Screen", "First Round", "Later Rounds", "Final Round", "Offer", "Accepted"}
ALIASES = {
    "phone screen": "Screen", "recruiter screen": "Screen", "screening": "Screen",
    "round 1": "First Round", "round1": "First Round", "first-round": "First Round",
    "round 2": "Later Rounds", "round2": "Later Rounds", "later round": "Later Rounds",
    "recruiter": "Recruiter Contact", "recruiter contacted": "Recruiter Contact",
    "submitted": "Applied", "": "Applied",
}


def parse_date(s):
    try:
        return dt.date.fromisoformat((s or "").strip()[:10])
    except Exception:
        return None


def norm_status(s):
    s = (s or "").strip()
    low = s.lower()
    if low in ALIASES:
        return ALIASES[low]
    for st in STAGES:
        if st.lower() == low:
            return st
    return s or "Applied"


def effective_status(r, today):
    st = norm_status(r.get("status"))
    ap = parse_date(r.get("date_applied"))
    if st == "Applied" and ap and (today - ap).days >= 30:
        return "Ghosted"
    return st


def reached_interview(r):
    return r["_st"] in INTERVIEW_STAGES or any((r.get(c) or "").strip() for c in INTERVIEW_DATES)


def responded(r):
    # "received" is only the automatic confirmation, not a reply from a person.
    return r["_st"] not in ("Applied", "Received", "Ghosted")


def split_sources(s):
    s = (s or "").strip()
    if not s:
        return ["Unknown"]
    parts = [p.strip() for p in s.replace(";", ",").split(",") if p.strip()]
    return parts or ["Unknown"]


def pct(n, t):
    return f"{n}/{t} ({100 * n / t:.0f}%)" if t else "0/0"


def main():
    ap = argparse.ArgumentParser(description="Tally job-application outcomes.")
    ap.add_argument("csv", nargs="?", default="applications-tracker.csv")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, for testing or back-dating")
    ap.add_argument("--no-write", action="store_true", help="print only; do not write tally.md")
    ap.add_argument("--write-ghosted", action="store_true",
                    help="persist Ghosted into the CSV (backs the file up first)")
    a = ap.parse_args()
    today = parse_date(a.today) if a.today else dt.date.today()
    if today is None:
        sys.exit("--today must be YYYY-MM-DD")
    if not os.path.exists(a.csv):
        sys.exit(f"Tracker not found: {a.csv}")

    with open(a.csv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = [r for r in reader if (r.get("company") or "").strip()]
    for r in rows:
        r["_st"] = effective_status(r, today)

    if a.write_ghosted and rows:
        shutil.copy(a.csv, a.csv + f".bak-{today.isoformat()}")
        for r in rows:
            if r["_st"] == "Ghosted" and norm_status(r.get("status")) == "Applied":
                r["status"] = "ghosted"
                ap_d = parse_date(r.get("date_applied"))
                if "status_date" in fields and ap_d:
                    r["status_date"] = (ap_d + dt.timedelta(days=30)).isoformat()
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    if not rows:
        print("No applications logged yet.")
        return

    total = len(rows)
    by_stage = collections.Counter(r["_st"] for r in rows)
    resp = sum(1 for r in rows if responded(r))
    interviewed = sum(1 for r in rows if reached_interview(r))
    offers = [r for r in rows if r["_st"] in ("Offer", "Accepted") or (r.get("offer_date") or "").strip()]
    undated = sum(1 for r in rows if not parse_date(r.get("date_applied")))

    wk0 = today - dt.timedelta(days=today.weekday())
    wk1 = wk0 - dt.timedelta(days=7)

    def wk_stats(start):
        g = [r for r in rows if (lambda x: bool(x) and start <= x < start + dt.timedelta(days=7))(
            parse_date(r.get("date_applied")))]
        return len(g), sum(1 for r in g if responded(r)), sum(1 for r in g if r["_st"] == "Rejected")

    this_w, last_w = wk_stats(wk0), wk_stats(wk1)
    active = [r for r in rows if responded(r) and r["_st"] not in CLOSED]

    L = []
    P = L.append
    P("# Job application tally")
    P("")
    P(f"_Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} (local time) from "
      f"{os.path.basename(a.csv)} (as of {today})._")
    P("")
    P("## Headline")
    P("")
    P(f"- Total applications: **{total}**" + (f" ({undated} with no exact apply date)" if undated else ""))
    P(f"- Response rate (any status other than Applied, Received, or Ghosted; rejections included): **{pct(resp, total)}**")
    P(f"- Interview rate (screen or beyond): **{pct(interviewed, total)}**")
    P(f"- Offers: **{len(offers)}**")
    P(f"- Active pipelines (past Applied, not closed): **{len(active)}**   |   "
      f"Awaiting response (Applied/Received): **{by_stage.get('Applied', 0) + by_stage.get('Received', 0)}**")
    P("")
    P("## By stage")
    P("")
    P("| Stage | Count |")
    P("|---|---|")
    for s in STAGES:
        P(f"| {s} | {by_stage.get(s, 0)} |")
    for s in sorted(by_stage):
        if s not in STAGES:
            P(f"| {s} (unrecognised) | {by_stage[s]} |")
    P("")
    P("## This week vs last week (by date_applied, weeks start Monday)")
    P("")
    P("| Week | Applications | Got a response | Rejected |")
    P("|---|---|---|---|")
    P(f"| This week ({wk0} to {wk0 + dt.timedelta(days=6)}) | {this_w[0]} | {this_w[1]} | {this_w[2]} |")
    P(f"| Last week ({wk1} to {wk1 + dt.timedelta(days=6)}) | {last_w[0]} | {last_w[1]} | {last_w[2]} |")
    P("")

    flags = []

    def breakdown(title, keyfn):
        g = collections.OrderedDict()
        for r in rows:
            for k in keyfn(r):
                s = g.setdefault(k, [0, 0, 0, 0])
                s[0] += 1
                if responded(r):
                    s[1] += 1
                if reached_interview(r):
                    s[2] += 1
                if r["_st"] == "Rejected":
                    s[3] += 1
        P(f"## {title}")
        P("")
        P("| Value | Applications | Responses | Interview+ | Rejected |")
        P("|---|---|---|---|---|")
        for k, s in sorted(g.items(), key=lambda kv: -kv[1][0]):
            note = ""
            if s[0] >= 20 and s[1] == 0:
                note = " **<- 20+ applications, no responses: rethink this**"
                flags.append(f"{title}: {k}")
            P(f"| {k} | {s[0]} | {s[1]} | {s[2]} | {s[3]} |{note}")
        P("")

    breakdown("By role type", lambda r: [(r.get("role_type") or "").strip() or "Unknown"])
    breakdown("By source (a posting found on two boards counts under both)",
              lambda r: split_sources(r.get("source")))
    breakdown("By resume version", lambda r: [(r.get("resume_version") or "").strip() or "Unknown"])

    P("## Active pipelines")
    P("")
    if active:
        P("| Company | Role | Stage | Since | Next action |")
        P("|---|---|---|---|---|")
        order = {s: i for i, s in enumerate(STAGES)}
        active.sort(key=lambda r: (-order.get(r["_st"], 0), r.get("company", "")))
        for r in active:
            P(f"| {r.get('company', '')} | {r.get('role', '')} | **{r['_st']}** | "
              f"{(r.get('status_date') or '').strip()} | {(r.get('next_action') or '').strip()} |")
    else:
        P("None.")
    P("")
    if flags:
        P("Groups with 20+ applications and no responses: " + "; ".join(flags))
        P("")
    if total < 20:
        P("Note: fewer than 20 applications. Treat these rates as anecdotes, not conclusions.")
        P("")

    out = "\n".join(L)
    print(out)
    if not a.no_write:
        dest = os.path.join(os.path.dirname(os.path.abspath(a.csv)), "tally.md")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"wrote {dest}")


if __name__ == "__main__":
    main()
