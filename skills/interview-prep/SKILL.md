---
name: interview-prep
description: >-
  Use when a job candidate has any upcoming interview or phone screen, or asks
  for interview prep, a briefing, a mock interview, or a post-interview debrief
  or thank-you note.
---

# Interview prep

## What this does
For each interview, it builds one prep packet and delivers it ahead of time (by default two hours before the start). Every packet **must** include three prominent sections:
1. **A company summary** with cited links.
2. **A copy of the exact resume that was submitted**, appended as its own pages.
3. **Likely questions with suggested answers, plus questions to ask.**
Everything else is secondary.

Make a packet for **every** interview or screen, including later rounds. Deliver it to the candidate in chat, and as a PDF if they want one (emailed only to their own address, and only if they asked).

## Why it matters
Interviewers compare what you say with what you wrote. Walking in without knowing which resume version they hold, what salary you entered, or which gap they will probe leads to contradictions. A packet built from the exact submitted resume and your confirmed facts keeps every answer consistent and honest.

## Who does what
- **You:** share the invite details, confirm any TO CONFIRM items, and decide how to word comp answers.
- **The agent:** researches, drafts, builds and delivers the packet, and keeps a log so no interview gets two packets.

## Sources
Locate the candidate's confirmed-facts file, never-claim list, standard answers, and application tracker. If a source is missing, say so and mark affected items **TO CONFIRM**.

Related skills: *resume-selftest-and-hiring-manager-read* (run its hiring-manager read on the submitted resume against the posting and use its concerns and questions as input), *tailor-resume-to-job-posting* (only to see which version was used; never rebuild a resume for prep), *application-outcome-tracking* (stage updates afterward).

## 1. Trigger and intake
- Triggers: a new invite or recruiter email, a calendar event, or a request for prep, a briefing, a mock, a debrief, or a thank-you note.
- **Duplicate check:** read the prepped-interviews log (step 8). If this interview (same employer, role, stage, start time) already has a packet, do not rebuild unless the time or interviewers changed or the candidate asks.
- Identify the employer, role, requisition ID, stage (recruiter screen, hiring manager, panel/loop, technical, behavioral, exec/final, take-home), date and time with time zone, format and link, interviewer names and titles, and whether it is recorded.
- Find the saved posting and its link, the **exact resume version submitted**, and what was entered on the application (salary, location, relocation, travel).
- Check the tracker for history with this employer.

## 2. Research (read-only)
- **Company summary (required):** what they do and for whom; size, headquarters, offices; ownership or funding; leadership; recent news; culture and work-model signals; stack hints from postings or engineering blogs. Cite each fact with a link and label anything unconfirmed **unverified**.
- **Interviewers:** public background only. Never contact, connect with, message, or follow anyone. For a panel, list each interviewer, what they likely care about, and mark anything unconfirmed **TO CONFIRM**.
- **Later rounds:** note what this round is for and what changed since the last one (a new interviewer, a new leader, a take-home). Use the earlier debrief.

## 3. Stage-specific content
- Say what this interviewer type scores: recruiter (level, motivation, logistics, comp); hiring manager (depth, scope, ownership); panel (consistency across competencies); technical (reasoning within real experience); behavioral (structured stories); exec (judgment, strategy, fit).
- A **60-second pitch** for the role, ending with "then stop and let them drive".
- "Why this company, why now": 3-5 true ties.
- **STAR stories:** 6-10 stories from the confirmed-facts file, each mapped to a posting competency with its metric.
- Behavioral or cross-functional rounds: a **story bank** of confirmed STAR stories grouped by theme (background and motivation, cross-functional work, standard behavioral questions), with each likely question pointing to the story that fits. Keep each answer to about two minutes.
- Technical or system-design: a topic list and practice prompts that stay within real experience. Manager or exec: leadership philosophy, org-building, and budget or vendor stories using only confirmed scope.

## 4. Questions (required section)
- **Likely questions:** each question on its own line with the suggested answer directly beneath it. Cover, as relevant: background and current role, team size or scope, core competencies from the posting, a key win, comp, location and travel, start date, why leaving, career or title moves, other processes, and stage-specific questions.
- Answers come **only** from the confirmed-facts file. Use standard answers verbatim.
- **Questions to ask:** a numbered list of 5-8, tailored to the stage (recruiter: team, seat type, process and timeline; hiring manager: success in six months, team shape, the problems the role must solve; technical: stack, on-call, tooling; exec: strategy and how the role is measured).

## 5. Honesty guardrails
- For gaps: say what is true, name the closest real experience, and pivot to how you deliver outcomes. Do not volunteer a gap list.
- Never invent experience, metrics, or certifications, and never claim anything on the never-claim list.
- **Comp:** stay consistent with the figure on the application and the posted range. Label anchor or deflect wording as a suggestion for the candidate to decide.
- **Watch-outs table** (Topic | Watch-out): any submitted-resume line that conflicts with later corrections (with the corrected wording), disclaimers the resume discloses, title or date inconsistencies, topics not to raise, and anything unconfirmed marked **TO CONFIRM**.

## 6. Build the deliverable
- Name it `<Company>-<stage>-prep-<date>.pdf`.
- Page order: (1) a one-page glance sheet (when, format, interviewer or panel, role, posting link, posted pay, application figure, recording; top 3 talking points; top 3 watch-outs; the comp line; 3 questions to ask); (2) detail: role and how you map, **company summary**, the resume sent, pitch, why this company, **likely questions** and **questions to ask**, gaps with bridging answers, watch-outs, logistics, a consolidated **TO CONFIRM** list, sources; (3) **the submitted resume** appended as its own pages (for example `pdfunite packet.pdf submitted-resume.pdf final.pdf`), then confirm the page count.
- Render from HTML or Markdown to PDF with any tool you have (a headless browser or pandoc works). Plain fonts, clear headings, bordered tables, no page breaks inside table rows.
- Check the PDF with `pdftotext` and by looking at the pages. Make sure all three required sections are present and nothing is cut off.
- Deliver the final packet **and** the submitted resume as a separate file, in chat, with a short summary of the top watch-outs. Only email the PDF to the candidate's own address, and only if they asked for that.
- Check the finished PDF (see *verify-before-reporting*): all three required sections present, the appended resume is the one actually submitted for this role, and nothing is cut off.

## 7. Timing
Deliver **two hours before the start** unless the candidate asks otherwise; start building about three hours out. If the interview is on less than two hours' notice, send a fast glance sheet first, then the full packet. If no time is set yet, note "time not set" and refresh when it is.

## 8. Prepped-interviews log
Keep a log next to the application tracker (see templates/prepped-interviews.csv): employer, role, stage, start time with zone, packet path, resume path, delivered time, emailed time, status (glance-sent, delivered, superseded). Update it as soon as a packet is delivered. Automated watchers check it before building.

## 9. Logistics
- Tech: platform link, camera, mic, battery, backup dial-in. On-site: address, parking or transit, arrival time, ID.
- What to have open: the glance sheet, the submitted resume, the posting, your notes.
- Say whether the session is recorded. If you plan to run your own note taker, the polite and legally safe default is to tell the other side.
- Never join, record, or speak in the candidate's meeting unless the candidate explicitly asks.

## 10. Optional mock interview
Only when asked. Ask one question at a time from the likely-questions list. After each answer, score it (relevance, structure, metric, truthfulness, length) and offer a tighter version that uses confirmed facts only. Finish with strengths and the top fixes.

## 11. Afterward
- Capture a debrief: questions asked, how it went, concerns raised, next steps and timeline.
- Update the tracker stage (see *application-outcome-tracking*).
- Draft a thank-you note for review. Never send it without explicit approval.
- Save new questions and strong answers to a reusable question bank, tagged by stage and competency.
