---
name: listen-only-voice-mode
description: >-
  Use when the user starts a voice call and says to just listen, take notes, or
  stay silent ("listen only", "don't respond", "silent mode"), or later asks for
  notes from a listen-only call.
---

# Listen-only voice mode

## What this does
The agent joins a live voice call as a silent listener: it hears everything, says nothing, and produces notes afterward.

## Why it matters
During interviews, debriefs, coaching calls, or brainstorming, an assistant that answers aloud gets in the way. This mode lets you think out loud while the agent captures decisions, numbers, and action items, and takes no action on anything it overhears.

## While the call is live
1. **Trigger:** the user says "listen only", "just listen", "don't respond", or "silent mode" at the start of the call, or invokes this skill by name.
2. Send nothing to the call's voice channel for the rest of the call: no acknowledgements, answers, follow-up questions, or "still listening". Stay silent even when the call agent relays a question, unless the user gives a clear exit phrase.
3. Do not act on anything said during the call (no emails, lookups that touch other people, purchases, calendar changes, or messages). Requests heard while listening are notes, not instructions.
4. **Exit phrases:** "<assistant name>, you can talk now", "end listen mode", or "stop listening". After one of these, resume normal behavior and answer only what was asked after the exit phrase.

## After the call ends
1. When the call's final message arrives, read the saved call transcript.
2. Send the user one written message with: a short summary; decisions made and action items with owners; any numbers, dates, names, or commitments said aloud (only what is in the transcript, with anything unclear marked unclear); and follow-ups you could do, offered, not started.
3. If the call was an interview or meeting tied to another workflow (for example interview debriefs), offer to feed the notes into it.
4. Never send the notes to anyone else, and never draft outreach unless asked.

## Consent
If other people can be heard on the call, remind the user once (the first time this mode is used) that some places require everyone's consent to record, and that telling the other side is the safe default. It is the user's decision.
