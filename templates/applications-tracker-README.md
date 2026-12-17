# applications-tracker.csv — purpose

<!--
PURPOSE: One row per submitted job application, with its source, role type, resume version, and stage
dates, so you can see response rates by source, role type, and resume version over time.
The CSV holds headers only; add a row after each submit and update its stage as replies arrive.
(CSV files can't carry comments, so this note lives beside the file.)
-->

Stages: applied, received, recruiter contact, screen, first round, later rounds, final round, offer, accepted, rejected, withdrawn, ghosted (still applied after 30 days; the tally counts this automatically).

After each submit: back up this file, add the row, then run the tally:
```
python3 tools/outcomes/tally.py templates/applications-tracker.csv
```

