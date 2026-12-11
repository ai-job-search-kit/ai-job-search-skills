# selftest: screener and hiring-manager self-test

Plays the employer's ATS / AI screener and a skeptical first-round hiring manager against a resume and a job posting. It uses **only** the ground truth in your facts file (real facts, real gaps, forbidden claims). Edit the facts file when you confirm something new; never edit the code to add experience.

## Install
- Python 3.9+.
- `pdftotext`, `pdfinfo`, `pdffonts`, `pdfimages` from poppler-utils (for PDF resumes). `.txt` and `.md` resumes work without it.
- `pip install python-docx` (only for `.docx` resumes).

## Run
```
cp facts.example.json facts.json        # then replace the fictional data with your own confirmed facts
python3 selftest.py --resume examples/sample-resume.txt --posting examples/postings/sample-posting.txt --no-llm
python3 selftest.py --resume my-resume.pdf --posting https://example.com/jobs/123 --facts facts.json --company "Example Co" --out-dir out/
python3 selftest.py ... --mode screener            # or: --mode hiring-manager
python3 selftest.py ... --analyst-score 58 --analyst-notes notes.md   # append your own manual read
python3 prefilter.py --resume my-resume.pdf --postings saved-postings/   # label many postings APPLY / STRETCH / DROP
```
The facts file is found from `--facts`, then `$SELFTEST_FACTS`, then `./facts.json`, then `facts.json` beside the script, and finally the fictional `facts.example.json`.

Outputs (in `--out-dir`, default the resume's folder): `screener-report.md`, `interview-prep.md`, `posting.txt`, `selftest-summary.json`.

## What it does
- Extracts resume text the way an ATS does and checks what is lost: private-use bullets, embedded images, columns, contact details outside the body, fonts, words in the DOCX that vanish from the PDF.
- Parses must-have and nice-to-have requirements from the posting (fetches Greenhouse links directly; reads saved .txt, .html, .json) and scores each *met / partial / missing* with a resume quote.
- Separates (a) truthful keywords you can add, (b) real gaps you must never add, and (c) topics your facts file does not document.
- Flags overclaims and inconsistencies: never-claim terms asserted positively, dates that differ from the facts file, unexpected date overlaps, headline titles never held, credentials worded above their level, numbers not in the facts file, and self-disclosed gap lists.
- Hiring-manager mode: concerns, likely phone-screen questions, and talking points built from your fact IDs. Nothing is invented; unknowns are marked TO CONFIRM.

Scoring: must-haves are worth 3 points, nice-to-haves 1; met = full, partial = half, missing = 0. Penalties: HIGH flag -5 (max -15), MED flag -2 (max -6), parse issue -3 (max -9). Bands: 62+ advance, 50-61 borderline, under 50 reject. A knockout must-have rejects regardless.
**It is a keyword and concept proxy, not an oracle.** Prose-style postings can score high because paragraphs become "must-haves". Validate it against your own outcomes (see the outcome-tracking skill).

## Optional local LLM persona
Off by default. To add a second, LLM-based screener persona, run any OpenAI-compatible local server (LM Studio, Ollama, llama.cpp) and set:
```
export LLM_URL=http://localhost:1234      # base URL; enables the persona
export LLM_MODEL=your-model-name
export LLM_SOCKS=host:port                # optional SOCKS5 proxy if the server is only reachable through one
```
A short health check runs first; if the server is down, the report is produced from the rule-based engine alone and says so. LLM output is verified: evidence quotes must exist in the resume, claims that contradict the facts file are forced to *missing*, and "keywords" containing a never-claim term are blocked. Small models tend to over-score, so weight the rule-based score and the figure recomputed from the model's own marks.

## facts.json schema
| Key | Meaning |
|---|---|
| `owner`, `location` | Display name and location (used in report text). |
| `actual_titles`, `titles_never_held` | Titles you held; titles a headline must not imply. |
| `expected_dates` | `[{org_regex, start "MM/YYYY", end "MM/YYYY" or "Present"}]`: flags a resume whose dates differ. |
| `accepted_overlaps` | `[{a_org_regex, b_org_regex, note}]`: overlaps you have confirmed are accurate (reported as INFO, not flags). |
| `tenure_claims` | `[{pattern with one capture group for N, years}]`: flags "N years at X" if N is wrong. |
| `credential_rules` | `[{pattern, severity, message, must_match?}]`: wording rules for licenses, clearances, certifications. |
| `knockouts` | `[{posting_pattern, message}]`: must-haves that auto-reject when your resume lacks them. |
| `forbidden_claims`, `forbidden_regex` | Never-claim list and the regex used to detect each in a resume. |
| `facts` | `[{id, tags, text}]`: confirmed facts, the only material talking points may use. |
| `concepts` | `{key: {label, posting, resume, status real/adjacent/gap/undocumented, adjacent_facts, claim}}`: skills and how a posting or resume mentions them. |
| `numbers_ok` | Numbers allowed to appear on a resume besides those in `facts`. |
| `watch_outs` | `[{concern, why, answer}]`: personal topics to prepare for in every hiring-manager read. |
| `question_bank` | `[{concept, q, facts}]`: likely questions, shown when the posting mentions the concept. |
| `noisy_concepts` | Concept keys too generic to suggest as "keywords to add". |

`facts.example.json` is entirely fictional. Never commit your real `facts.json`; the repository's `.gitignore` excludes it.
