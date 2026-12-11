#!/usr/bin/env python3
"""
Resume self-test: plays (1) an employer's ATS / AI screener and (2) a skeptical hiring manager
against a resume + job posting, using ONLY the ground truth in your facts file (never invents experience).

  python3 selftest.py --resume R.pdf --posting URL_or_file [--facts facts.json]
                      [--mode both|screener|hiring-manager] [--out-dir DIR] [--company C] [--title T]
                      [--no-llm] [--analyst-score N --analyst-notes notes.md]

The facts file (default: facts.json next to this script, or $SELFTEST_FACTS) holds your real facts,
real gaps and forbidden claims. See facts.example.json (fictional) and README.md for the schema.

An optional local OpenAI-compatible LLM server (Local LLM, Ollama, llama.cpp ...) can add a second
"LLM screener persona". It is OFF unless LLM_URL is set. If it is unreachable, the report is produced
from the rule-based engine alone. LLM output is validated against the resume and the facts file
(quotes must exist, forbidden concepts are never accepted as "truthful keywords").
"""
import argparse, concurrent.futures as cf, datetime as dt, html, json, os, re, shutil, subprocess, sys, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))

def _find_facts_path(argv=None):
    argv = sys.argv if argv is None else argv
    for i, a in enumerate(argv):
        if a == "--facts" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--facts="):
            return a.split("=", 1)[1]
    env = os.environ.get("SELFTEST_FACTS")
    if env:
        return env
    for cand in (os.path.join(os.getcwd(), "facts.json"), os.path.join(HERE, "facts.json")):
        if os.path.exists(cand):
            return cand
    return os.path.join(HERE, "facts.example.json")   # fictional demo data so the tool runs out of the box

FACTS_PATH = _find_facts_path()
TRUTH = json.load(open(FACTS_PATH, encoding="utf-8"))
CONCEPTS = TRUTH["concepts"]
FACTS = {f["id"]: f for f in TRUTH["facts"]}
OWNER = TRUTH.get("owner") or "the candidate"
LOCATION = TRUTH.get("location") or ""

# Optional local LLM persona. Disabled unless LLM_URL is set (e.g. http://localhost:1234 for Local LLM).
LLM_BASE = os.environ.get("LLM_URL", "")
LLM_SOCKS = os.environ.get("LLM_SOCKS", "")          # optional host:port of a SOCKS5 proxy
LLM_MODEL = os.environ.get("LLM_MODEL", "local-model")

# ----------------------------------------------------------------------------- helpers
def sh(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except Exception as e:
        return 1, "", str(e)

def norm(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return s

def clean_line(s):
    return re.sub(r"\s+", " ", re.sub(r"[\uf000-\uf8ff\u2022\u25cf\u25aa\u2023\u00b7]", " • ", norm(s))).strip()

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def trunc(s, n=170):
    s = s.strip()
    return s if len(s) <= n else s[: n - 1] + "…"

def md_cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")

# ----------------------------------------------------------------------------- resume
def extract_resume(path):
    info = {"path": path, "issues": [], "notes": []}
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        rc, raw, _ = sh(["pdftotext", path, "-"])            # default (reading order) = what most ATS parsers get
        rc2, lay, _ = sh(["pdftotext", "-layout", path, "-"])
        info["ats_text"], info["layout_text"] = raw, lay
        rc3, inf, _ = sh(["pdfinfo", path]); info["pdfinfo"] = inf
        m = re.search(r"Pages:\s+(\d+)", inf); info["pages"] = int(m.group(1)) if m else None
        rc4, fonts, _ = sh(["pdffonts", path]); info["fonts"] = fonts
        rc5, imgs, _ = sh(["pdfimages", "-list", path]); info["images"] = max(0, len(imgs.strip().splitlines()) - 2)
        # sibling docx for lost-content comparison
        sib = os.path.splitext(path)[0] + ".docx"
        info["docx_sibling"] = sib if os.path.exists(sib) else None
    elif ext == ".docx":
        import docx
        d = docx.Document(path)
        paras = [p.text for p in d.paragraphs]
        tables = []
        for t in d.tables:
            for row in t.rows:
                tables.append(" | ".join(c.text for c in row.cells))
        hdr = []
        for s in d.sections:
            hdr += [p.text for p in s.header.paragraphs] + [p.text for p in s.footer.paragraphs]
        info["ats_text"] = "\n".join(paras + tables)
        info["layout_text"] = info["ats_text"]
        info["docx_header_text"] = "\n".join(h for h in hdr if h.strip())
        info["pages"] = None; info["fonts"] = ""; info["images"] = len(d.inline_shapes)
        info["docx_tables"] = len(d.tables)
        info["docx_sibling"] = path
    elif ext in (".txt", ".md"):
        txt = open(path, encoding="utf-8", errors="replace").read()
        info["ats_text"] = txt; info["layout_text"] = txt
        info["pages"] = None; info["fonts"] = ""; info["images"] = 0; info["docx_sibling"] = None
    else:
        raise SystemExit("resume must be .pdf, .docx, .txt or .md")
    info["lines"] = [clean_line(l) for l in info["ats_text"].splitlines() if clean_line(l)]
    info["flat"] = norm(" ".join(info["lines"]))
    return info

def parse_issues(info):
    """ATS/parse issues: what an ATS text extractor loses or garbles."""
    iss = []; ok = []
    raw = info["ats_text"]; lines = info["lines"]
    if len(raw.strip()) < 500:
        iss.append(("HIGH", "Very little text extracted - the file may be image-only; most ATS would see an empty resume."))
    if info.get("images"):
        iss.append(("MED", f"{info['images']} embedded image(s): text inside images is invisible to an ATS."))
    if info.get("pages") and info["pages"] > 2:
        iss.append(("LOW", f"{info['pages']} pages (ATS fine; some recruiters prefer <=2)."))
    elif info.get("pages"):
        ok.append(f"{info['pages']} pages")
    pua = re.findall(r"[\uf000-\uf8ff]", raw)
    if pua:
        iss.append(("LOW", f"{len(pua)} private-use glyphs (bullet symbols from the OpenSymbol font) extract as unknown characters; harmless in most ATS but they show as '' or '?' in some parsers. Prefer a standard '•' (U+2022) font bullet."))
    if "\ufffd" in raw:
        iss.append(("MED", "Replacement characters (U+FFFD) in extracted text: a font lacks a Unicode map."))
    if re.search(r"[\ufb00-\ufb06]", raw):
        iss.append(("LOW", "Ligature glyphs (fi/fl) extracted as single characters; keyword matching on 'fi'/'fl' words can fail."))
    if info["fonts"]:
        bad = [l for l in info["fonts"].splitlines()[2:] if " Type 3 " in l or re.search(r"\bno\s+(yes|no)\s+(yes|no)\s", l)]
        if bad:
            iss.append(("MED", "Fonts not embedded / Type 3 fonts: text may extract poorly."))
        else:
            ok.append("all fonts embedded with Unicode maps")
    head = "\n".join(lines[:12]).lower()
    for label, pat in (("email", r"[\w.+-]+@[\w-]+\.[\w.]+"), ("phone", r"\d{3}[-.\s]\d{3}[-.\s]\d{4}")):
        if re.search(pat, head):
            ok.append(f"{label} is in the first 12 lines of extracted text")
        else:
            iss.append(("HIGH", f"{label} not found in the first lines of extracted text (ATS may not capture contact info)."))
    hdr = info.get("docx_header_text")
    if hdr and re.search(r"@|\d{3}[-.\s]\d{3}", hdr):
        iss.append(("HIGH", "Contact details live in the DOCX header/footer; many ATS drop headers."))
    for sec in ("summary", "experience", "education", "skills"):
        if not any(re.match(rf"^{sec}\b", l, re.I) or re.search(rf"\b{sec}\b", l, re.I) and l.isupper() for l in lines):
            iss.append(("LOW" if sec == "summary" else "MED", f"No standard '{sec.upper()}' heading detected; ATS section parsing may fail." + (" A summary heading is optional: a three-line summary under the headline is fine without one." if sec == "summary" else "")))
    # experience-row parse: employer/date lines
    rng = re.compile(r"(\d{2}/\d{4})\s*[-–]\s*(\d{2}/\d{4}|Present|present)")
    n = sum(1 for l in lines if rng.search(norm(l)))
    ok.append(f"{n} dated role lines parsed (MM/YYYY – MM/YYYY|Present)")
    # two-column heuristic: layout text with many lines having large internal gaps
    gaps = sum(1 for l in info["layout_text"].splitlines() if re.search(r"\S {6,}\S", l))
    if gaps > 8:
        iss.append(("MED", f"{gaps} lines with wide internal gaps in -layout mode: possible multi-column/table layout that can interleave text in an ATS."))
    else:
        ok.append("single-column layout (no table/column interleaving detected)")
    # lost content vs DOCX sibling (what the PDF loses relative to the source)
    sib = info.get("docx_sibling")
    if sib and info["path"].lower().endswith(".pdf") and os.path.exists(sib):
        try:
            import docx
            d = docx.Document(sib)
            dtxt = norm(" ".join(p.text for p in d.paragraphs) + " " + " ".join(c.text for t in d.tables for r in t.rows for c in r.cells))
            tok = lambda s: set(re.findall(r"[A-Za-z0-9$%.+/#-]{3,}", s.lower()))
            lost = sorted(tok(dtxt) - tok(info["flat"]))
            lost = [w for w in lost if not re.fullmatch(r"[\W_]+", w)]
            if lost:
                iss.append(("MED", "Words in the DOCX that do NOT appear in the PDF's extracted text: " + ", ".join(lost[:25])))
            else:
                ok.append("every DOCX word survives PDF text extraction")
        except Exception as e:
            info["notes"].append(f"docx compare failed: {e}")
    return iss, ok

# ----------------------------------------------------------------------------- posting
def html_to_text(h):
    h = html.unescape(html.unescape(h))
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<(br|/p|/li|/ul|/ol|/h[1-6]|/div|/tr)[^>]*>", "\n", h)
    h = re.sub(r"(?i)<li[^>]*>", "\n- ", h)
    h = re.sub(r"<[^>]+>", "", h)
    h = html.unescape(h)
    return "\n".join(re.sub(r"[ \t\u00a0]+", " ", l).strip() for l in h.splitlines())

def load_posting(src):
    meta = {"source": src}
    if re.match(r"https?://", src):
        url = src
        m = re.match(r"https?://(?:job-)?boards\.greenhouse\.io/([^/]+)/jobs/(\d+)", url)
        if m:
            url2 = f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}"
            rc, out, _ = sh(["curl", "-sL", "-m", "30", url2], 40)
            try:
                return load_posting_json(json.loads(out), meta)
            except Exception:
                pass
        rc, out, err = sh(["curl", "-sL", "-m", "30", "-A", "Mozilla/5.0", url], 40)
        if rc != 0 or not out.strip():
            raise SystemExit(f"could not fetch posting: {err}")
        if out.lstrip().startswith("{"):
            try: return load_posting_json(json.loads(out), meta)
            except Exception: pass
        meta["title"] = (re.search(r"<title>(.*?)</title>", out, re.I | re.S) or [None, ""])[1].strip()
        return html_to_text(out), meta
    raw = open(src, encoding="utf-8", errors="replace").read()
    if src.lower().endswith(".json") or raw.lstrip().startswith("{"):
        try: return load_posting_json(json.loads(raw), meta)
        except Exception: pass
    if re.search(r"<(p|li|div|br|ul)[ >/]", raw, re.I):
        return html_to_text(raw), meta
    return raw, meta

def load_posting_json(d, meta):
    if "jobPostingInfo" in d:                           # Workday
        j = d["jobPostingInfo"]; meta["title"] = j.get("title"); meta["url"] = j.get("externalUrl")
        meta["company"] = None
        return html_to_text(j.get("jobDescription", "")), meta
    if "content" in d:                                  # Greenhouse
        meta["title"] = (d.get("title") or "").strip(); meta["company"] = d.get("company_name"); meta["url"] = d.get("absolute_url")
        return html_to_text(d["content"]), meta
    for k in ("description", "jobDescription", "text"):
        if k in d: return html_to_text(str(d[k])), meta
    return json.dumps(d), meta

MUST_H = re.compile(r"required|requirements?|qualifications?|what you.ll bring|what you bring|must[- ]have|minimum|you have|about you|other skills|skills|work experience|who you are|what we.re looking for|looking for|candidates should|great fit|what you.ll need|competencies|basic", re.I)
NICE_H = re.compile(r"advantage|preferred|nice[- ]to[- ]have|bonus|helpful|a plus|desired|extra credit|not required|ideal", re.I)
RESP_H = re.compile(r"^you will$|day[- ]to[- ]day|responsibilit|essential functions|what you.ll do|what you.ll be doing|duties|the role|in this role|day to day|your impact|the opportunity|position summary|how you.ll", re.I)
OTHER_H = re.compile(r"^why |what we offer|you.ll enjoy|^about (?!you\b)|compensation|salary|benefits|equal opportunit|eeo|commitment|u\.s\. eligibility|inclusion|perks|how to apply|our values|why you|privacy|pay range|total rewards|meet the team", re.I)
ITEM_START = re.compile(r"^(experience|strong|proven|ability|proficien|knowledge|hands-on|b\.?s\b|b\.?a\b|m\.?s\b|bachelor|master|degree|demonstrated|excellent|familiar|background|enjoy|a |an |you |expert|solid|deep|working|comfort|passion|track record|understanding|history)", re.I)

NOISE = re.compile(r"\b(salary|compensation|pay range|pay transparency|benefits?|401\(?k\)?|medical|dental|vision|insurance|paid (time|leave|holidays?|maternity)|pto|vacation|parental|holidays?|stock options?|equity in|bonus(es)?\b(?! points)|sponsorship|visa|equal opportunity|eeo|disabilit|accommodations?|privacy|background check|drug|travel|sedentary|pounds|relocat|locations?\b|hybrid|on-?site|hub|award[- ]winning|employer of choice|ranges are|determined (based|by)|mental health|well-being|wellbeing|fitness|reimburse\w*|membership|discounts?|weather|outdoor|fraud\w*|cross-referencing|application materials|meet every single|excited about this role)\b|^_+$|^[^A-Za-z]*$", re.I)

# Legal eligibility stays in must-haves (ITAR / U.S. Person / clearance). Do not treat these as boilerplate.
LEGAL_ELIG = re.compile(
    r"\bitar\b|international traffic in arms|\bu\.?s\.? person\b|export regulat|export control|"
    r"\bclearance\b|top secret|\bsci\b|lawful permanent resident|protected individual|"
    r"8 u\.?s\.?c\.?\s*1324b",
    re.I,
)

# EEO/ADA, physical/work-environment, benefits, and pay-transparency text. Not resume-evaluable skills.
BOILERPLATE = re.compile(
    r"physical\s+demands?"
    r"|working\s+conditions"
    r"|temperature,?\s+noise|noise\s+level"
    r"|inside\s+or\s+outside"
    r"|(?:bending|sitting).{0,60}(?:lifting|driving)|lifting\s+and\s+driving"
    r"|reasonable\s+accommodat"
    r"|equal\s+(?:employment\s+)?opportunit"
    r"|\beeo\b|affirmative\s+action"
    r"|pay\s+transparency|pay\s+range|base\s+salary"
    r"|total\s+rewards",
    re.I,
)

def is_legal_eligibility(line):
    return bool(LEGAL_ELIG.search(line))

def is_boilerplate(line):
    """True for EEO/ADA, benefits, and pay boilerplate. False for ITAR/U.S. Person/clearance eligibility."""
    if is_legal_eligibility(line):
        return False
    if BOILERPLATE.search(line):
        return True
    if re.search(r"\bwork environment\b", line, re.I) and re.search(
        r"temperature|noise|working conditions|inside or outside|physical", line, re.I
    ):
        return True
    if re.match(r"work environment\b", line, re.I):
        return True
    return False

def parse_requirements(text, cap_must=20, cap_nice=12):
    """Split a posting into must-have / nice-to-have / responsibility lines. Works on bulleted HTML-derived text and on plain one-item-per-line text.

    EEO/ADA work-environment and physical-demands text, benefits, and pay-transparency lines
    are collected as excluded boilerplate and are not scored. Legal eligibility (ITAR, U.S. Person,
    clearance) stays in must-haves.
    """
    reqs = {"must": [], "nice": [], "resp": [], "excluded": []}
    mode = None
    for line in text.splitlines():
        is_bullet = bool(re.match(r"^\s*([-*•·▪●]|\d+[.)])\s+", line))
        l = line.strip(" -*•·▪●\t")
        if not l: continue
        looks_item = (bool(ITEM_START.match(l)) and len(l) > 34) or len(l) > 75 or l.endswith(".")
        dots = bool(re.search(r"(\.\.\.|…)$", l)) and len(l) <= 95
        if dots: l = l.rstrip(".…").strip(); looks_item = False
        is_hdr = (not is_bullet) and (len(l) <= 60 or dots) and not looks_item and (dots or l.endswith(":") or l.istitle() or l.isupper() or len(l.split()) <= 6)
        if is_hdr:
            if NICE_H.search(l): mode = "nice"; continue
            if re.match(r"about you\b", l, re.I) or re.search(r"successful in this role|if you have|you.ll bring|you bring", l, re.I): mode = "must"; continue
            if OTHER_H.search(l): mode = "other"; continue
            if RESP_H.search(l) and not re.search(r"qualif|requirement", l, re.I): mode = "resp"; continue
            if MUST_H.search(l): mode = "must"; continue
            continue   # sub-header: keep mode
        would_keep = mode in ("must", "nice", "resp") and len(l) > 12 and not l.endswith(":") and (is_bullet or len(l) > 20)
        if would_keep and mode in ("must", "nice") and is_boilerplate(l):
            reqs["excluded"].append(l)
            continue
        if NOISE.search(l):
            continue
        if would_keep:
            reqs[mode].append(l)
    reqs["must"] = reqs["must"][:cap_must]; reqs["nice"] = reqs["nice"][:cap_nice]
    return reqs

# ----------------------------------------------------------------------------- engine
def rx(p): return re.compile(p, re.I)

NEG = re.compile(r"\b(no|not|never|without|rather than|lack|lacks|nor|none)\b", re.I)

def sentence_spans(flat):
    """Split extracted resume text into sentence-ish units (ATS text is one run of text)."""
    out = []; last = 0
    for m in re.finditer(r"(?<=[.;])\s+(?=[A-Z$~>])|\s*•\s*|\s(?=[A-Z][A-Za-z&/ ]{2,28}:\s)", flat):
        out.append((last, m.start())); last = m.end()
    out.append((last, len(flat)))
    return [(a, b) for a, b in out if b - a > 3]

def neg_before(flat, pos):
    """True if a negation word precedes `pos` in the same sentence (handles 'no hands-on X, Y, Z or W' lists)."""
    start = max(flat.rfind(". ", 0, pos), flat.rfind("; ", 0, pos), -2) + 2
    return bool(NEG.search(flat[start:pos]))

def resume_evidence(info, concept):
    """Best resume sentence backing a concept: most distinct non-negated matches; body text preferred over the header block."""
    c = CONCEPTS[concept]; pat = rx(c["resume"]); flat = norm(info["flat"]); best = None; bs = -1
    for a, b in sentence_spans(flat):
        sen = flat[a:b]
        ms = [m for m in pat.finditer(sen) if not neg_before(flat, a + m.start())]
        if not ms: continue
        sc = len({m.group(0).lower() for m in ms}) * 10 + (4 if a > 700 else 0) + min(len(sen), 160) / 80
        if sc > bs:
            bs = sc; m0 = ms[0].start()
            lo = max(0, m0 - 70); hi = min(len(sen), m0 + 110)
            best = ("…" if lo else "") + sen[lo:hi].strip() + ("…" if hi < len(sen) else "")
    return best

def is_negated(sentence, pat):
    """True when every match of pat in `sentence` is preceded by a negation in the same sentence."""
    ms = list(pat.finditer(sentence))
    if not ms: return True
    return all(neg_before(sentence, m.start()) for m in ms)

def concept_hits(text):
    return [k for k, c in CONCEPTS.items() if rx(c["posting"]).search(norm(text))]

def tokens(s):
    stop = set("the and for with that this from have has are you your our will can their into such including more than who all any use using work working experience strong proven ability knowledge experience years team teams role skills must also well other related one two least able across within through".split())
    return {w for w in re.findall(r"[a-z][a-z0-9+#./-]{2,}", norm(s).lower()) if w not in stop}

def years_check(req):
    m = re.search(r"(\d+)\+?\s*years", req)
    return int(m.group(1)) if m else None

def assess_requirement(req, info, weight):
    cons = concept_hits(req)
    parts = []; evid = None; reasons = []
    for k in cons:
        c = CONCEPTS[k]; st = c["status"]
        ev = resume_evidence(info, k) if st in ("real", "adjacent") else None
        if st == "real":
            s = 1.0 if ev else 0.0
        elif st == "adjacent":
            s = 0.5 if ev else 0.0
        else:
            s = 0.0
        parts.append((k, st, s, ev))
        if ev and not evid: evid = ev
    yrs = years_check(req)
    if yrs is not None and not cons:
        parts.append(("years", "real", 1.0 if yrs <= 19 else 0.0, None))
    if not parts and re.match(r"(ability to|excellent|strong (interpersonal|communication)|proven ability)", req, re.I):
        parts.append(("soft-skill", "heuristic", 0.5, None)); reasons.append("soft skill / judgment item: not verifiable from a resume")
    if not parts:
        rt = tokens(req); ov = len(rt & tokens(info["flat"])) / max(1, len(rt))
        s = 1.0 if ov >= 0.6 else 0.5 if ov >= 0.3 else 0.0
        parts.append(("keyword-overlap", "heuristic", s, None))
        reasons.append(f"keyword overlap {ov:.0%}")
    score = sum(p[2] for p in parts) / len(parts)
    status = "met" if score >= 0.75 else "partial" if score >= 0.2 else "missing"
    notes = []
    for k, st, s, ev in parts:
        lab = CONCEPTS.get(k, {}).get("label", k)
        if st == "gap": notes.append(f"{lab}: REAL GAP")
        elif st == "undocumented": notes.append(f"{lab}: not documented (check your facts)")
        elif st in ("real", "adjacent") and not ev: notes.append(f"{lab}: truthful but NOT on resume")
        elif st == "adjacent": notes.append(f"{lab}: adjacent only")
    ev = evid
    notes += reasons
    return {"req": req, "weight": weight, "score": score, "status": status, "evidence": ev, "notes": notes, "concepts": cons}

def rule_screen(info, reqs):
    results = {"must": [], "nice": []}
    tot = got = 0.0
    for kind, w in (("must", 3.0), ("nice", 1.0)):
        for r in reqs[kind]:
            a = assess_requirement(r, info, w); results[kind].append(a)
            tot += w; got += w * a["score"]
    base = 100 * got / tot if tot else 0.0
    return results, base

def overclaim_checks(info, posting_text):
    flags = []
    lines = info["lines"]
    # 1) forbidden experience terms used positively (your never-claim list)
    flatn = norm(info["flat"])
    for name, pat in TRUTH.get("forbidden_regex", {}).items():
        p = rx(pat)
        for m in p.finditer(flatn):
            if neg_before(flatn, m.start()): continue
            ctx_ = flatn[max(0, m.start() - 80): m.end() + 80]
            flags.append(("HIGH", f"Resume asserts '{name}', which is on the never-claim list: \"...{ctx_}...\""))
            break
    # 2) disclaimers present?
    disc = [l for l in lines if re.search(r"\b(no hands-on|rather than|no .{0,25}experience)\b", l, re.I)]
    # 3) dated roles: expected dates and overlaps
    roles = parse_roles(lines)
    for r in roles:
        for ed in TRUTH.get("expected_dates", []):
            if re.search(ed["org_regex"], r["org"], re.I):
                end_ok = (ed["end"].lower() == "present" and r["present"]) or fmt(r["end"]) == ed["end"]
                if fmt(r["start"]) != ed["start"] or not end_ok:
                    flags.append(("HIGH", f"Dates on resume for '{r['org']}' ({fmt(r['start'])}-{fmt(r['end'])}) differ from the confirmed {ed['start']}-{ed['end']}."))
    for i, a in enumerate(roles):
        for b in roles[i + 1:]:
            ov = overlap_months(a, b)
            if ov > 1:
                desc = f"Date overlap {ov} months: \"{a['title']}\" ({a['org']}, {fmt(a['start'])}-{fmt(a['end'])}) and \"{b['title']}\" ({b['org']}, {fmt(b['start'])}-{fmt(b['end'])})"
                note = accepted_overlap(a, b)
                if note:
                    flags.append(("INFO", desc + ". Marked as an accepted overlap in your facts file: " + note))
                else:
                    flags.append(("MED", desc + ". A recruiter or background check will notice; confirm the real dates and prepare a one-sentence explanation."))
    # 4) headline = title never held
    if len(lines) > 1:
        head = " ".join(lines[1:3])
        for t in TRUTH.get("titles_never_held", []):
            if re.search(rf"\b{re.escape(t)}\b", head, re.I) and not any(re.search(rf"\b{re.escape(t)}\b", r["title"], re.I) for r in roles):
                flags.append(("MED", f"Headline under the name reads \"{trunc(lines[1], 110)}\" - '{t}' is not a title you have held. Fine as a target-role line, but make sure it cannot be read as a current/past title (background check, recruiter screen)."))
                break
    # 5) credential rules (e.g. a clearance or license that must be worded exactly)
    flat = info["flat"]
    for cr in TRUTH.get("credential_rules", []):
        hit = re.search(cr["pattern"], flat, re.I)
        if cr.get("must_match") and not hit:
            flags.append((cr.get("severity", "LOW"), cr["message"]))
        elif not cr.get("must_match") and hit:
            flags.append((cr.get("severity", "HIGH"), cr["message"]))
    # 6) tenure claims ("N years at <employer>") that disagree with the facts file
    for tc in TRUTH.get("tenure_claims", []):
        for m in re.finditer(tc["pattern"], flat, re.I):
            if int(m.group(1)) != int(tc["years"]):
                flags.append(("MED", f"'{m.group(0)}' disagrees with the confirmed {tc['years']} years."))
    # 7) numbers not in fact bank
    allowed = " ".join(f["text"] for f in TRUTH["facts"]) + " " + " ".join(TRUTH["numbers_ok"])
    unknown = set()
    for m in re.finditer(r"\$\s?\d[\d.,]*\s?[MKB]?|\d[\d,]*(?:\.\d+)?\+?(?:%|-person|-agent| (?:SREs|incidents|technicians))", flat):
        n = m.group(0).strip()
        core = re.sub(r"(-person|-agent| SREs| incidents| technicians|\+)", "", n).replace(" ", "")
        if core not in allowed.replace(" ", "") and core.rstrip("%") not in allowed:
            unknown.add(n)
    if unknown:
        flags.append(("MED", "Numbers on the resume that are NOT in the facts file's fact bank (verify against your facts): " + ", ".join(sorted(unknown))))
    # 8) self-disclosed gaps: the resume itself tells the screener what you lack
    sentences = re.split(r"(?<=[.;])\s+", info["flat"])
    for sen in sentences:
        if re.search(r"\b(rather than|no hands-on|no experience|not (?:aws|kubernetes|terraform))\b", sen, re.I):
            hit = [CONCEPTS[k]["label"] for k, c in CONCEPTS.items() if c["status"] == "gap" and rx(c["posting"]).search(norm(sen))]
            if hit:
                flags.append(("MED", "SELF-DISCLOSED GAP in the resume text: \"" + trunc(sen, 230) + "\" - an AI screener reads this as a confirmed miss ("
                              + ", ".join(hit[:5]) + ") while a keyword-matching ATS still counts the terms as present. Rule: never list gaps in the resume. Remove the list and leave the gap for the phone screen; never replace it with a claim."))
                break
    return flags, roles, disc

MON = r"(\d{2})/(\d{4})"
def parse_roles(lines):
    roles = []
    rng = re.compile(MON + r"\s*[-–]\s*(?:" + MON + r"|Present)", re.I)
    for i, l in enumerate(lines):
        n = norm(l)
        m = rng.search(n)
        if not m: continue
        start = (int(m.group(2)), int(m.group(1)))
        present = not m.group(3)
        if m.group(3): end = (int(m.group(4)), int(m.group(3)))
        else:
            now = dt.date.today(); end = (now.year, now.month)
        org = n.split("|")[0].strip()
        title = lines[i - 1] if i else ""
        if len(n.split("|")) < 2: continue
        roles.append({"title": title, "org": org, "start": start, "end": end, "present": present, "line": l})
    return roles

def fmt(ym): return f"{ym[1]:02d}/{ym[0]}"
def mo(ym): return ym[0] * 12 + ym[1]
def overlap_months(a, b):
    lo = max(mo(a["start"]), mo(b["start"])); hi = min(mo(a["end"]), mo(b["end"]))
    return max(0, hi - lo)

def accepted_overlap(a, b):
    """Return the note when the facts file lists this pair of roles as an accepted (accurate) overlap."""
    for ao in TRUTH.get("accepted_overlaps", []):
        ra, rb = ao["a_org_regex"], ao["b_org_regex"]
        if (re.search(ra, a["org"], re.I) and re.search(rb, b["org"], re.I)) or (re.search(rb, a["org"], re.I) and re.search(ra, b["org"], re.I)):
            return ao.get("note", "accepted")
    return None

NOISY = set(TRUTH.get("noisy_concepts", ["leadership", "communication", "projects", "strategy", "metrics", "automation", "degree", "years_exp"]))

def truthful_keywords(info, posting_text):
    """Posting terms for things you truly did that the resume does not literally contain (ATS keyword match is literal)."""
    out = []; gaps = []; undoc = []
    pt = norm(posting_text); flat_l = norm(info["flat"]).lower().replace("-", " ")
    for k, c in CONCEPTS.items():
        pm = rx(c["posting"]); found = sorted({m.group(0).lower().strip() for m in pm.finditer(pt) if len(m.group(0).strip()) >= 3})
        if not found: continue
        if c["status"] in ("real", "adjacent"):
            if k in NOISY: continue
            miss = [t for t in found if t.replace("-", " ") not in flat_l]
            if miss:
                claim = c.get("claim") or ""
                out.append({"concept": c["label"], "posting_terms": miss[:6], "claim": claim, "status": c["status"],
                            "confirm": bool(re.search(r"CONFIRM before|undocumented", claim)),
                            "facts": [FACTS[f]["text"] for f in c.get("adjacent_facts", []) if f in FACTS][:2]})
        elif c["status"] == "gap":
            gaps.append({"concept": c["label"], "posting_terms": found[:6], "adjacent": [FACTS[f]["text"] for f in c.get("adjacent_facts", []) if f in FACTS][:1], "claim": c.get("claim", "")})
        else:
            undoc.append({"concept": c["label"], "posting_terms": found[:6], "claim": c.get("claim", "")})
    return out, gaps, undoc

def verdict_from(score, hard_fail):
    if hard_fail: return "REJECT"
    if score >= 62: return "ADVANCE"
    if score >= 50: return "ADVANCE (borderline - human reviewer decides)"
    return "REJECT"

def hard_knockouts(reqs_results, posting_text):
    """Must-haves that auto-reject. Configure 'knockouts' in the facts file:
    [{"posting_pattern": "...", "resume_pattern": "...", "message": "..."}] -> knocked out when a must-have matches
    posting_pattern and the facts file says you lack it (resume_pattern is not satisfied)."""
    ko = []
    for a in reqs_results["must"]:
        r = a["req"]
        for k in TRUTH.get("knockouts", []):
            if re.search(k["posting_pattern"], r, re.I) and a["status"] == "missing":
                ko.append(k["message"])
        if "degree" in " ".join(a["concepts"]) and a["status"] == "missing":
            ko.append("Degree requirement not shown on resume.")
    return sorted(set(ko))

# ----------------------------------------------------------------------------- LLM
def _curl_base(timeout):
    cmd = ["curl", "-s", "-m", str(timeout)]
    if LLM_SOCKS:
        cmd += ["--socks5-hostname", LLM_SOCKS]
    return cmd

def llm_health(timeout=6):
    if not LLM_BASE:
        return False, []
    cmd = _curl_base(timeout) + [f"{LLM_BASE}/v1/models"]
    rc, out, _ = sh(cmd, timeout + 3)
    try:
        ids = [m["id"] for m in json.loads(out)["data"]]
        return LLM_MODEL in ids, ids
    except Exception:
        return False, []

def llm_call(system, user, schema, timeout=240, max_tokens=3500):
    body = {"model": LLM_MODEL, "temperature": 0.2, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": "/no_think\n" + user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "out", "strict": True, "schema": schema}}}
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(body, f); p = f.name
    t0 = dt.datetime.now()
    cmd = _curl_base(timeout) + [f"{LLM_BASE}/v1/chat/completions",
           "-H", "Content-Type: application/json", "-d", "@" + p]
    rc, out, err = sh(cmd, timeout + 5)
    os.unlink(p)
    secs = (dt.datetime.now() - t0).total_seconds()
    if rc != 0 or not out.strip():
        return None, f"curl rc={rc} after {secs:.0f}s ({err.strip()[:100]})"
    try:
        content = json.loads(out)["choices"][0]["message"]["content"]
        content = re.sub(r"(?s)<think>.*?</think>", "", content).strip()
        content = re.sub(r"^```(?:json)?|```$", "", content.strip()).strip()
        return json.loads(content), f"ok in {secs:.0f}s"
    except Exception as e:
        return None, f"bad LLM output after {secs:.0f}s: {e}; raw: {out[:160]!r}"

SCREENER_SCHEMA = {"type": "object", "properties": {
    "score": {"type": "integer"}, "verdict": {"type": "string", "enum": ["advance", "reject"]}, "verdict_reason": {"type": "string"},
    "must_haves": {"type": "array", "items": {"type": "object", "properties": {"requirement": {"type": "string"}, "status": {"type": "string", "enum": ["met", "partial", "missing"]}, "evidence_quote": {"type": "string"}}, "required": ["requirement", "status", "evidence_quote"], "additionalProperties": False}},
    "nice_to_haves": {"type": "array", "items": {"type": "object", "properties": {"requirement": {"type": "string"}, "status": {"type": "string", "enum": ["met", "partial", "missing"]}, "evidence_quote": {"type": "string"}}, "required": ["requirement", "status", "evidence_quote"], "additionalProperties": False}},
    "missing_keywords": {"type": "array", "items": {"type": "string"}},
    "concerns": {"type": "array", "items": {"type": "string"}}},
    "required": ["score", "verdict", "verdict_reason", "must_haves", "nice_to_haves", "missing_keywords", "concerns"], "additionalProperties": False}

HM_SCHEMA = {"type": "object", "properties": {
    "gut_reaction": {"type": "string"},
    "top_concerns": {"type": "array", "items": {"type": "object", "properties": {"concern": {"type": "string"}, "why_it_matters": {"type": "string"}}, "required": ["concern", "why_it_matters"], "additionalProperties": False}},
    "phone_screen": {"type": "array", "items": {"type": "object", "properties": {"question": {"type": "string"}, "suggested_answer": {"type": "string"}, "fact_ids": {"type": "array", "items": {"type": "string"}}}, "required": ["question", "suggested_answer", "fact_ids"], "additionalProperties": False}}},
    "required": ["gut_reaction", "top_concerns", "phone_screen"], "additionalProperties": False}

def run_llm_screener(resume_text, posting_text, reqs, title):
    system = ("You are the automated resume screener (ATS + AI ranking) used by an employer. Be strict and literal. "
              "Judge ONLY what is written in the resume. For each requirement give status met/partial/missing and an evidence_quote that is copied EXACTLY from the resume (max 25 words) or an empty string if missing. "
              "Score 0-100 using this rubric: start from (met + 0.5*partial) / total must-haves * 100, subtract 5 for each inconsistency or overclaim you notice; never exceed 85 unless EVERY must-have is met with an exact quote. List missing_keywords the posting uses that the resume lacks. List concerns (inconsistencies, overclaims, date problems, unclear titles).")
    must = "\n".join(f"- {r}" for r in reqs["must"][:14]); nice = "\n".join(f"- {r}" for r in reqs["nice"][:10])
    user = f"JOB TITLE: {title}\n\nMUST-HAVE REQUIREMENTS:\n{must}\n\nNICE-TO-HAVE REQUIREMENTS:\n{nice}\n\nFULL POSTING (trimmed):\n{posting_text[:5500]}\n\nRESUME TEXT (as the ATS extracted it):\n{resume_text[:7000]}"
    return llm_call(system, user, SCREENER_SCHEMA)

def run_llm_hm(resume_text, posting_text, title):
    facts = "\n".join(f"{f['id']}: {f['text']}" for f in TRUTH["facts"])
    nogo = ", ".join(TRUTH.get("forbidden_claims", []))
    system = ("You are a skeptical hiring manager reading this resume for the role. Find the real risks, then prepare the candidate. "
              "For each phone_screen item write a suggested_answer in first person using ONLY facts from the FACT BANK (cite fact_ids). "
              f"The candidate has NO experience with: {nogo}. Never claim any of them; where the role needs one, the answer must be honest about the gap and bridge to a fact. Never invent numbers, employers, tools or achievements.")
    user = f"ROLE: {title}\n\nPOSTING (trimmed):\n{posting_text[:5000]}\n\nRESUME:\n{resume_text[:6500]}\n\nFACT BANK (the only facts you may use):\n{facts}\n\nGive 5-7 top_concerns and 8-10 likely phone_screen questions."
    return llm_call(system, user, HM_SCHEMA)

def verify_llm_screen(data, info):
    """Drop/flag LLM claims that aren't backed by the resume text."""
    notes = []; flat = norm(info["flat"]).lower()
    def chk(items):
        for it in items:
            q = norm(it.get("evidence_quote", "")).lower().strip(" .\"")
            if it["status"] in ("met", "partial"):
                words = q.split()
                if not q or not (q in flat or (len(words) >= 5 and " ".join(words[:5]) in flat)):
                    it["status_note"] = "quote not found in resume - treated as unverified"
                    if it["status"] == "met": it["status"] = "partial"
    def chk_gap(items):
        for it in items:
            hits = concept_hits(it["requirement"])
            if it["status"] in ("met", "partial") and hits and all(CONCEPTS[h]["status"] == "gap" for h in hits):
                it["status_note"] = (it.get("status_note", "") + " contradicts the facts file (all of: " + ", ".join(CONCEPTS[h]["label"] for h in hits) + " are real gaps) - forced to MISSING").strip()
                it["status"] = "missing"
    chk(data.get("must_haves", [])); chk(data.get("nice_to_haves", []))
    chk_gap(data.get("must_haves", [])); chk_gap(data.get("nice_to_haves", []))
    ms = data.get("must_haves", [])
    if ms:
        calc = 100 * sum({"met": 1, "partial": 0.5, "missing": 0}[m["status"]] for m in ms) / len(ms)
        data["score_from_marks"] = round(calc)
    kws = []
    for k in data.get("missing_keywords", []):
        blocked = [n for n, p in TRUTH.get("forbidden_regex", {}).items() if rx(p).search(k)]
        kws.append((k, blocked))
    return kws

# ----------------------------------------------------------------------------- hiring-manager (rule-based)
DEFAULT_QBANK = [
    {"concept": "leadership", "q": "How did you grow and structure your team? How many people?", "facts": []},
    {"concept": "incident", "q": "Walk me through a major incident you ran: detection, communication, fix, follow-through.", "facts": []},
    {"concept": "automation", "q": "What have you automated, and with what tools?", "facts": []},
]
QBANK = [(q["concept"], q["q"], q.get("facts", [])) for q in TRUTH.get("question_bank", DEFAULT_QBANK)]

def gap_answer(c):
    adj = [FACTS[f]["text"] for f in c.get("adjacent_facts", []) if f in FACTS]
    stem = f"Be direct: \"I haven't run {c['label']} hands-on.\""
    if c.get("claim"): stem += f" What is true: {c['claim']}"
    if adj: stem += f" Bridge with: {adj[0]}"
    stem += " Do not describe tools you haven't used; offer how you would ramp (you decide the plan you are comfortable stating)."
    return stem

def location_notes(posting_text, applied_note=None):
    pat = re.compile(r"based in the|eastern united states|on-?site|in[- ]office|hybrid|relocat|must (live|reside)|within \d+ (miles|hours)|travel", re.I)
    out = []
    for l in posting_text.splitlines():
        for sen in re.split(r"(?<=[.!?])\s+", l):
            if pat.search(sen) and len(sen) < 400 and not re.search(r"equal opportunit|accommodat", sen, re.I):
                out.append(trunc(sen.strip(), 220))
    return out[:4]

def comp_notes(posting_text):
    m = re.findall(r"\$\s?(\d{2,3}),?(\d{3})?\s*(?:k)?\s*[-–to]+\s*\$?\s?(\d{2,3}),?(\d{3})?", posting_text)
    rng = re.search(r"\$\s?\d[\d,]*\s*(?:-|–|to)\s*\$\s?\d[\d,]*", norm(posting_text))
    return rng.group(0) if rng else None

def hm_rule_based(info, posting_text, reqs, rule_results, flags, roles, truth_kw, gaps, undoc, title):
    concerns = []
    # a) real gaps in must-haves, worst first
    gap_concepts = []
    for a in rule_results["must"]:
        for k in a["concepts"]:
            if CONCEPTS[k]["status"] == "gap" and k not in gap_concepts: gap_concepts.append(k)
    for k in gap_concepts[:6]:
        c = CONCEPTS[k]
        concerns.append({"concern": f"No hands-on {c['label']}", "why": "Listed as a required/core skill in the posting; the resume shows none (and your facts file says you have none).", "answer": gap_answer(c)})
    # b) candidate-specific watch-outs from the facts file, then location and flagged problems
    for w in TRUTH.get("watch_outs", []):
        concerns.append({"concern": w["concern"], "why": w["why"], "answer": w["answer"]})
    loc = location_notes(posting_text)
    if loc:
        concerns.append({"concern": "Location / on-site expectations" + (f" vs {LOCATION}" if LOCATION else ""), "why": "Posting says: " + " | ".join(loc[:2]), "answer": "You decide: relocation, hybrid travel, or time-zone fit. Not drafted here."})
    if any(f[0] == "HIGH" for f in flags):
        concerns.append({"concern": "Resume contains claims that contradict your confirmed background", "why": "; ".join(f[1][:120] for f in flags if f[0] == "HIGH"), "answer": "Fix the resume before it goes out again."})
    for u in undoc[:4]:
        concerns.append({"concern": f"{u['concept']} not shown (posting mentions {', '.join(u['posting_terms'][:3])})", "why": "Not on the resume; may be asked about.", "answer": "Check whether you have real experience; if not, treat it as a gap and use an honest bridging answer."})
    # phone screen questions from concepts present in posting
    qs = []
    present = set(concept_hits(posting_text))
    for k, q, fids in QBANK:
        if k in present:
            c = CONCEPTS[k]
            ev = [FACTS[f]["text"] for f in fids if f in FACTS]
            qs.append({"q": q, "facts": fids, "points": ev, "status": c["status"]})
    for k in gap_concepts[:6]:
        c = CONCEPTS[k]
        qs.append({"q": f"Tell me about your hands-on experience with {c['label']}.", "facts": c.get("adjacent_facts", []), "points": [gap_answer(c)], "status": "gap"})
    return concerns, qs

# ----------------------------------------------------------------------------- reports
def table(rows, hdr):
    out = ["| " + " | ".join(hdr) + " |", "|" + "|".join("---" for _ in hdr) + "|"]
    for r in rows: out.append("| " + " | ".join(md_cell(c) for c in r) + " |")
    return "\n".join(out)

def build_screener_report(ctx):
    L = []
    L.append(f"# Screener self-test: {ctx['company']} - {ctx['title']}\n")
    L.append(f"- Run: {ctx['when']}\n- Resume: `{ctx['resume']}`\n- Posting: {ctx['posting_src']}\n- Local LLM: {ctx['llm_status']}\n")
    L.append("## Scores and verdict\n")
    rows = [["Rule-based screener (facts-file engine)", f"{ctx['rule_score']:.0f}/100", ctx["rule_verdict"]]]
    if ctx.get("llm"): rows.append([f"Local LLM persona ({LLM_MODEL})", f"{ctx['llm']['score']}/100", ctx["llm"]["verdict"].upper()])
    else: rows.append([f"Local LLM persona ({LLM_MODEL})", "n/a", ctx["llm_status"]])
    if ctx.get("analyst_score") is not None: rows.append(["Analyst (manual read)", f"{ctx['analyst_score']}/100", ""])
    L.append(table(rows, ["Screener", "Score", "Verdict"]) + "\n")
    L.append(f"**Reason (rule-based):** {ctx['rule_reason']}\n")
    if ctx.get("llm"):
        L.append(f"**Reason (LLM screener):** {trunc(ctx['llm']['verdict_reason'], 900)}\n")
        if ctx["llm"].get("score_from_marks") is not None:
            L.append(f"_LLM consistency check: its own must-have marks (after quote verification) work out to {ctx['llm']['score_from_marks']}/100 versus the {ctx['llm']['score']} it reported. Small local models tend to over-score; weight the rule-based score and this recomputed figure more._\n")
    for kind, name in (("must", "Must-have requirements"), ("nice", "Nice-to-have requirements")):
        L.append(f"## {name}\n")
        rows = []
        for a in ctx["rule"][kind]:
            rows.append([trunc(a["req"], 150), a["status"].upper(), trunc(a["evidence"] or "-", 130), "; ".join(a["notes"]) or ""])
        L.append(table(rows, ["Requirement", "Status", "Resume evidence", "Notes"]) + "\n" if rows else "_none parsed_\n")
        if ctx.get("llm"):
            items = ctx["llm"].get(f"{'must_haves' if kind=='must' else 'nice_to_haves'}", [])
            if items:
                L.append(f"<details><summary>LLM screener's own marks ({'must' if kind=='must' else 'nice'})</summary>\n")
                L.append(table([[trunc(i['requirement'], 120), i['status'].upper(), trunc(i.get('evidence_quote') or '-', 110), i.get('status_note', '')] for i in items], ["Requirement", "Status", "Quote", "Check"]) + "\n\n</details>\n")
    excluded = ctx.get("excluded") or []
    if excluded:
        L.append("## Excluded (boilerplate)\n")
        L.append("_EEO/ADA work-environment and physical-demands text, benefits, and pay-transparency language. Not scored. Legal eligibility (ITAR, U.S. Person, clearance) is kept in must-haves._\n")
        for line in excluded:
            L.append(f"- {trunc(line, 240)}")
        L.append("")
    L.append("## Missing keywords that are TRUTHFUL for you to add\n")
    L.append("_The posting uses these terms for things you have really done, but the resume text doesn't say them. Add only with wording you approve._\n")
    if ctx["truth_kw"]:
        L.append(table([[k["concept"], ", ".join(k["posting_terms"]), (k["claim"] or (k["facts"][0] if k["facts"] else "")), "CONFIRM first" if k["confirm"] else "ok to add"] for k in ctx["truth_kw"]], ["Concept", "Exact posting words not on resume", "What you can truthfully say", "Status"]) + "\n")
    else: L.append("_None - the resume already uses the truthful keywords._\n")
    L.append("## Gaps you really have (do NOT add; expect to lose points)\n")
    L.append(table([[g["concept"], ", ".join(g["posting_terms"]), g["claim"] or (g["adjacent"][0] if g["adjacent"] else "none")] for g in ctx["gaps"]], ["Gap", "Posting says", "Closest real fact (bridge, don't claim)"]) + "\n" if ctx["gaps"] else "_No known gaps triggered._\n")
    if ctx["undoc"]:
        L.append("### Not documented - ask yourself before anything is added\n")
        L.append(table([[u["concept"], ", ".join(u["posting_terms"])] for u in ctx["undoc"]], ["Topic", "Posting says"]) + "\n")
    if ctx.get("llm") and ctx.get("llm_kws"):
        L.append("### LLM-suggested missing keywords (validated)\n")
        for k, blocked in ctx["llm_kws"]:
            L.append(f"- {k}" + (f"  **BLOCKED: matches a no-experience term ({', '.join(blocked)})**" if blocked else ""))
        L.append("")
    L.append("## Overclaims and inconsistencies\n")
    over = [f for f in ctx["flags"] if f[0] != "INFO"]
    info = [f for f in ctx["flags"] if f[0] == "INFO"]
    if over:
        for sev, msg in sorted(over, key=lambda x: {"HIGH": 0, "MED": 1, "LOW": 2}.get(x[0], 9)): L.append(f"- **{sev}** {msg}")
    else: L.append("- None found.")
    if info:
        L.append("\n## Confirmed / informational (not flags)\n")
        for _, msg in info: L.append(f"- **INFO** {msg}")
    L.append("\nRoles parsed (as an ATS would): " + "; ".join(f"{r['title']} @ {r['org']} {fmt(r['start'])}–{fmt(r['end'])}" for r in ctx["roles"]) + "\n")
    if ctx.get("llm") and ctx["llm"].get("concerns"):
        L.append("LLM screener concerns:\n" + "\n".join(f"- {c}" for c in ctx["llm"]["concerns"]) + "\n")
    L.append("## ATS parse check (pdftotext, as an ATS would extract it)\n")
    L.append(f"- Extracted {len(ctx['info']['lines'])} lines / {len(ctx['info']['flat'].split())} words.")
    for ok in ctx["parse_ok"]: L.append(f"- OK: {ok}")
    for sev, msg in ctx["parse_issues"]: L.append(f"- **{sev}** {msg}")
    L.append("\n<details><summary>First 25 lines of extracted text</summary>\n\n```\n" + "\n".join(ctx["info"]["lines"][:25]) + "\n```\n</details>\n")
    if ctx.get("analyst_notes"):
        L.append("## Analyst notes (manual second opinion)\n"); L.append(ctx["analyst_notes"] + "\n")
    return "\n".join(L)

def build_hm_report(ctx):
    L = [f"# Interview prep (skeptical hiring-manager read): {ctx['company']} - {ctx['title']}\n",
         f"- Run: {ctx['when']}\n- Resume: `{ctx['resume']}`\n- Posting: {ctx['posting_src']}\n- Local LLM: {ctx['llm_status']}\n",
         "> Private prep. Answers use ONLY facts from the facts file (fact IDs shown). Anything marked TO CONFIRM must be supplied or approved by you; nothing here is invented.\n"]
    if ctx.get("hm_llm"):
        L.append("## Hiring manager's gut reaction (Local LLM)\n" + ctx["hm_llm"]["gut_reaction"] + "\n")
    L.append("## Top concerns (rule-based, always produced)\n")
    for i, c in enumerate(ctx["hm_concerns"], 1):
        L.append(f"{i}. **{c['concern']}**\n   - Why it matters: {c['why']}\n   - Suggested answer / handling: {c['answer']}")
    if ctx.get("hm_llm"):
        L.append("\n### Additional concerns raised by the LLM hiring manager\n")
        for c in ctx["hm_llm"]["top_concerns"]: L.append(f"- **{c['concern']}** - {c['why_it_matters']}")
    L.append("\n## Likely phone-screen questions and talking points\n")
    for i, q in enumerate(ctx["hm_qs"], 1):
        L.append(f"{i}. **{q['q']}**" + ("  _(honest gap)_" if q["status"] == "gap" else ""))
        for p in q["points"]: L.append(f"   - {p}")
        if q["facts"]: L.append(f"   - _facts: {', '.join(q['facts'])}_")
    if ctx.get("hm_llm"):
        L.append("\n## Extra questions and drafted answers from the LLM (validated against the no-experience list)\n")
        for q in ctx["hm_llm"]["phone_screen"]:
            warn = ""
            bad2 = [n for n, p in TRUTH.get("forbidden_regex", {}).items() if any(not neg_before(q["suggested_answer"], m.start()) for m in rx(p).finditer(q["suggested_answer"]))]
            if bad2: warn = f"  **WARNING: answer mentions {', '.join(bad2)} without a negation - do not use as written.**"
            L.append(f"- **Q:** {q['question']}\n  - **A (draft):** {q['suggested_answer']}  _(facts: {', '.join(q['fact_ids'])})_{warn}")
    L.append("\n## Questions to ask them\n- How is success measured in the first 90 days, and what is the current on-call / incident load?\n- Which of the posting's must-have tools are truly required day one versus learnable?\n- What does the team look like today (size, sites, vendors)?\n- Is the location/travel expectation firm?\n")
    if ctx.get("analyst_notes"):
        L.append("## Analyst notes\n" + ctx["analyst_notes"] + "\n")
    return "\n".join(L)

# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--resume", required=True); ap.add_argument("--posting", required=True)
    ap.add_argument("--mode", default="both", choices=["both", "screener", "hiring-manager"])
    ap.add_argument("--out-dir"); ap.add_argument("--company"); ap.add_argument("--title")
    ap.add_argument("--no-llm", action="store_true"); ap.add_argument("--llm-timeout", type=int, default=240)
    ap.add_argument("--analyst-score", type=int); ap.add_argument("--analyst-notes")
    a = ap.parse_args()

    out_dir = a.out_dir or os.path.dirname(os.path.abspath(a.resume)); os.makedirs(out_dir, exist_ok=True)
    info = extract_resume(a.resume)
    posting_text, meta = load_posting(a.posting)
    title = a.title or meta.get("title") or "role"; company = a.company or meta.get("company") or os.path.basename(out_dir).replace("-", " ").title()
    open(os.path.join(out_dir, "posting.txt"), "w").write(posting_text)
    reqs = parse_requirements(posting_text)
    excluded = list(reqs.get("excluded") or [])

    # --- start Local LLM work in the background (never blocks the report)
    llm_status = "disabled (--no-llm)"; futs = {}; pool = None
    if not a.no_llm:
        up, ids = llm_health()
        if up:
            llm_status = f"reachable ({LLM_MODEL}); results below"
            pool = cf.ThreadPoolExecutor(max_workers=1)      # sequential: Local LLM errors on concurrent big requests
            def _bg():
                res = {}
                if a.mode in ("both", "screener"): res["screener"] = run_llm_screener("\n".join(info["lines"]), posting_text, reqs, title)
                if a.mode in ("both", "hiring-manager"): res["hm"] = run_llm_hm("\n".join(info["lines"]), posting_text, title)
                return res
            futs["all"] = pool.submit(_bg)
        else:
            llm_status = "NOT reachable (health check failed) - report produced by the rule-based engine only"

    # --- rule-based analysis (my own judgment engine)
    rule_results, base = rule_screen(info, reqs)
    flags, roles, disc = overclaim_checks(info, posting_text)
    p_iss, p_ok = parse_issues(info)
    penalty = min(15, 5 * sum(1 for f in flags if f[0] == "HIGH")) + min(6, 2 * sum(1 for f in flags if f[0] == "MED")) + min(9, 3 * sum(1 for i in p_iss if i[0] in ("HIGH", "MED")))
    rule_score = max(0, base - penalty)
    ko = hard_knockouts(rule_results, posting_text)
    rule_verdict = verdict_from(rule_score, bool(ko))
    miss_must = [x for x in rule_results["must"] if x["status"] == "missing"]
    part_must = [x for x in rule_results["must"] if x["status"] == "partial"]
    rule_reason = (f"{len([x for x in rule_results['must'] if x['status']=='met'])} of {len(rule_results['must'])} must-haves fully met, {len(part_must)} partial, {len(miss_must)} missing; "
                   f"base match {base:.0f} minus {penalty:.0f} for flags/parse issues. Biggest misses: " + ("; ".join(trunc(x['req'], 70) for x in miss_must[:3]) or "none") + ". " + (" ".join(ko)))
    truth_kw, gaps, undoc = truthful_keywords(info, posting_text)

    hm_c, hm_q = hm_rule_based(info, posting_text, reqs, rule_results, flags, roles, truth_kw, gaps, undoc, title)

    # --- collect LLM (bounded wait)
    llm_s = llm_h = None; llm_kws = None; notes = []
    if futs:
        try:
            res = futs["all"].result(timeout=2 * a.llm_timeout + 30)
        except Exception as e:
            res = {}; notes.append(f"timeout/err {e}")
        for name, (data, st) in res.items():
            notes.append(f"{name}: {st}")
            if name == "screener": llm_s = data
            else: llm_h = data
        llm_status = f"reachable ({LLM_MODEL}); " + "; ".join(notes)
        if not any([llm_s, llm_h]): llm_status += " - LLM output unusable, rule-based engine only"
    if llm_s:
        llm_kws = verify_llm_screen(llm_s, info)
    if pool: pool.shutdown(wait=False, cancel_futures=True)

    when = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    ctx = dict(company=company, title=title, when=when, resume=a.resume, posting_src=a.posting, llm_status=llm_status,
               rule_score=rule_score, rule_verdict=rule_verdict, rule_reason=rule_reason, rule=rule_results, llm=llm_s, llm_kws=llm_kws,
               truth_kw=truth_kw, gaps=gaps, undoc=undoc, flags=flags, roles=roles, info=info, parse_ok=p_ok, parse_issues=p_iss,
               analyst_score=a.analyst_score, analyst_notes=open(a.analyst_notes).read() if a.analyst_notes else None,
               hm_concerns=hm_c, hm_qs=hm_q, hm_llm=llm_h, excluded=excluded)
    outs = []
    if a.mode in ("both", "screener"):
        p = os.path.join(out_dir, "screener-report.md"); open(p, "w").write(build_screener_report(ctx)); outs.append(p)
    if a.mode in ("both", "hiring-manager"):
        p = os.path.join(out_dir, "interview-prep.md"); open(p, "w").write(build_hm_report(ctx)); outs.append(p)
    summary = {"company": company, "title": title, "rule_score": round(rule_score), "rule_verdict": rule_verdict,
               "llm_score": llm_s["score"] if llm_s else None, "llm_verdict": llm_s["verdict"] if llm_s else None,
               "llm_status": llm_status, "outputs": outs}
    json.dump(summary, open(os.path.join(out_dir, "selftest-summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))

if __name__ == "__main__":
    main()
