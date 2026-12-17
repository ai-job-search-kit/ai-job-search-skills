---
name: verify-before-reporting
description: >-
  Use before telling the user about research results (job postings, company
  facts, pay ranges, links), and after any change the agent makes (an
  application submitted, a tracker row added, a resume rebuilt, a saved
  draft), before calling it done.
---

# Verify before reporting

## What this does
It adds a check step before the agent reports anything. Research results are re-checked against their sources before they are sent. Changes are read back from the place they were made before they are called done.

## Why it matters
Job postings close, pay ranges differ between a job board and the employer's own site, and links can point to a different requisition. A form can show an error after a submit, or a submit can succeed while the confirmation page fails to load. A tracker row can be written to the wrong file. Reporting a stale or unchecked result as fact wastes the user's time or leads to a wrong decision. A short check catches these before they reach the user.

## Who does what
- **You:** say when something you were told turned out to be wrong, so the check can be tightened.
- **The agent:** checks first, then reports, and labels anything it could not confirm.

## A. Fact-check pass (before sending research results)
1. List every pay figure, link, date, location or remote status, and factual claim in the result you are about to send.
2. Check each one fresh against its source: open the posting, page, or email again. Do not rely on an earlier read, a search snippet, or a job-board copy when the employer's own posting is available.
3. Check that each link opens the posting or page it claims to, and that the posting is still open.
4. Flag inconsistencies, such as a job board saying "remote" while the employer's form says on-site, a pay range that differs between sources, or a location that is unclear.
5. Label anything you could not confirm as **unverified**. Never present an unverified figure, link, or claim as confirmed.

## B. Confirm-it-stuck check (after a change)
1. After a change, go back and read it from the source:
   - **Application submitted:** the confirmation page or message, the employer's candidate portal, or the "application received" email. If none has appeared yet, say the submit looked successful but confirmation is still pending, and check again later.
   - **Tracker updated:** reopen the tracker file and confirm the new row or stage is there, with the right values.
   - **Resume rebuilt:** check the page count and that the text copies out in order.
   - **Saved draft or file:** open it and compare it with what was intended.
2. Compare what the source shows with what was intended.
3. Only report it done if it matches. If it doesn't, fix it and check again, or tell the user exactly what didn't take.

## Rules
- A fact-check pass comes before research results go to the user.
- A confirm-it-stuck check comes after every change, before reporting it done.
- Say plainly what was checked and what is still pending. "Submitted" and "confirmed" are different claims; do not mix them up.
