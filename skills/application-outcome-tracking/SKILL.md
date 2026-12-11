---
name: application-outcome-tracking
description: >-
  Use weekly, after each submitted application, and whenever the user asks how
  the job search is going, to track every application's outcome (received,
  rejection, recruiter outreach, interview, assessment) and report response
  rates by source, role type, and resume version.
---

# Application outcome tracking

## What this does
It keeps one table of every application and its stage over time, then summarizes how the search is going: how many reached each stage and which sources, role types, and resume versions get responses.

## Why it matters
Without tracking you cannot tell whether silence comes from the resume, the channel, or the roles you target. You also lose track of follow-ups and risk applying twice. Each reply or rejection becomes feedback you can act on, and it is the only honest way to validate whether the self-test score predicts anything.

## Who does what
- **You:** report replies, recruiter messages, and interviews, especially ones that do not arrive by email.
- **The agent:** logs applications, updates stages, calculates rates, and suggests adjustments without making them for you.

## Files
- `templates/applications-tracker.csv`: the registry (one row per application).
- `tools/outcomes/tally.py`: prints counts by stage and response rates by source, role type, and resume version.

## After each submit
Append a row: date, company, role, requisition ID, source (job board, company site, referral), role type (manager or IC), resume version, salary entered, status. Then rerun the tally.

## Refresh (weekly, or when asked)
1. Review new replies. If you have mailbox access, use **read-only** queries by employer name or sender domain; otherwise ask the user to forward or describe replies. Update each application's stage and date.
2. Add any applications that are missing from the tracker.
3. Report in this order: interview requests, assessments, and recruiter outreach (urgent), then rejections, then rates.
4. Show counts by stage and response rates by source, role type, and resume version. Say plainly when the sample is small.
5. If a source, role type, or resume version gets no responses after about 20 applications, say so and suggest adjusting the targeting or resume angle. It is the user's call.
6. When a fact is corrected or a gap confirmed, suggest updating the facts file, the never-claim list, and the base resumes.

Stages: applied, received, recruiter contact, screen, first round, later rounds, final round, offer, rejected, withdrawn.

## Rules
Treat email as read-only. Never reply to a recruiter or send any message without the user's explicit approval. Messages on social networks are not email: note them by hand.
