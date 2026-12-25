"""Resume tailoring that only rewords what is already there.

The AI proposes new wording for single bullets. Each proposal is checked in code for
claims the original did not make, and nothing reaches the PDF until the user ticks it.
"""
import re
from pathlib import Path

import llm

BULLETS = "•●▪■◦‣∙·*–-\uf0b7\u2043"
EXPERIENCE = re.compile(r"^(work |professional |employment |relevant |career )?(experience|history|employment)\s*:?$", re.I)
OTHER_HEADER = re.compile(
    r"^(education|academic|skills|technical skills|core competencies|key skills|certifications?|awards?|"
    r"publications?|projects?|personal projects|languages?|references|contact|summary|professional summary|"
    r"objective|profile|interests|volunteer\w*|training)\b.{0,20}$", re.I)
NUMBER_WORDS = {"two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "dozen", "dozens",
                "hundred", "hundreds", "thousand", "thousands", "million", "millions", "billion", "billions",
                "double", "doubled", "triple", "tripled", "half", "halved", "quarter"}
SCOPE_WORDS = {"led", "lead", "leading", "managed", "managing", "headed", "directed", "owned", "owning",
               "spearheaded", "architected", "founded", "supervised", "mentored", "sole", "expert", "award"}


# ── Reading bullets out of the PDF ──────────────────────────
def _rows(page):
    """Visual rows: spans sharing a baseline and sitting close together."""
    lines = [ln for b in page.get_text("dict")["blocks"] if b.get("type") == 0 for ln in b["lines"]
             if abs(ln["dir"][0] - 1) < 0.01]
    rows = []
    for ln in lines:
        spans = [s for s in ln["spans"] if s["text"].strip()]
        if not spans:
            continue
        y = spans[0]["origin"][1]
        for row in reversed(rows[-3:]):
            if abs(row["y"] - y) < 2 and -1 <= spans[0]["bbox"][0] - row["spans"][-1]["bbox"][2] < 40:
                row["spans"] += spans
                break
        else:
            rows.append({"y": y, "spans": spans})
    for r in rows:
        r["text"] = "".join(s["text"] if i == 0 or s["text"][0] == " " or
                            s["bbox"][0] - r["spans"][i - 1]["bbox"][2] < 1 else " " + s["text"]
                            for i, s in enumerate(r["spans"])).strip()
    return rows


def _body(row):
    """The row without its bullet mark: (spans, text)."""
    spans = list(row["spans"])
    if spans[0]["text"].strip() in set(BULLETS):
        spans = spans[1:]
    text = row["text"].lstrip(BULLETS + " \t")
    return spans, text


def extract_bullets(pdf_path, limit=14):
    import pymupdf as fitz
    doc = fitz.open(pdf_path)
    found, in_experience, saw_experience = [], False, False
    for page_no, page in enumerate(doc):
        links = [fitz.Rect(l["from"]) for l in page.get_links()]
        current = None
        for row in _rows(page):
            text = row["text"]
            if len(text) < 45 and EXPERIENCE.match(text):
                in_experience = saw_experience = True
                current = None
                continue
            if len(text) < 45 and OTHER_HEADER.match(text):
                in_experience, current = False, None
                continue
            first = row["spans"][0]
            is_bullet = text[0] in BULLETS and len(text) > 2
            if is_bullet:
                spans, body = _body(row)
                if not spans or not body:
                    current = None
                    continue
                # A mark inside the first span ("- Built ..."): measure where the words start
                x0 = spans[0]["bbox"][0]
                lead = len(spans[0]["text"]) - len(spans[0]["text"].lstrip(BULLETS + " \t"))
                if lead:
                    x0 += (spans[0]["bbox"][2] - x0) * lead / max(len(spans[0]["text"]), 1)
                current = {"page": page_no, "x0": x0, "text": body, "experience": in_experience,
                           "rows": [{"y": row["y"], "top": first["bbox"][1], "bottom": first["bbox"][3],
                                     "x0": x0, "x1": row["spans"][-1]["bbox"][2]}],
                           "size": spans[-1]["size"], "font": spans[-1]["font"], "flags": spans[-1]["flags"],
                           "color": spans[-1]["color"]}
                found.append(current)
            elif current and abs(first["bbox"][0] - current["x0"]) < 6 \
                    and abs(first["size"] - current["size"]) < 0.6 \
                    and 0 < row["y"] - current["rows"][-1]["y"] < current["size"] * 1.9:
                current["text"] += " " + text
                current["rows"].append({"y": row["y"], "top": first["bbox"][1], "bottom": first["bbox"][3],
                                        "x0": first["bbox"][0], "x1": row["spans"][-1]["bbox"][2]})
            else:
                current = None
        for b in (b for b in found if b["page"] == page_no):
            b["linked"] = any(l.intersects(fitz.Rect(r["x0"], r["top"], r["x1"], r["bottom"]))
                              for l in links for r in b["rows"])
    for b in found:
        same = [r["x1"] for o in found if o["page"] == b["page"] and abs(o["x0"] - b["x0"]) < 6 for r in o["rows"]]
        b["right"] = max(same)
    doc.close()
    keep = [b for b in found if (b["experience"] or not saw_experience) and not b["linked"] and len(b["text"]) > 25]
    for i, b in enumerate(keep):
        b["id"] = i
    return keep[:limit]


# ── Checking claims ─────────────────────────────────────────
def _numbers(text):
    return {n.rstrip(".,") for n in re.findall(r"\d[\d,.]*", text)}


def _words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def _has(term, text):
    return re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", text.lower()) is not None


def _named_terms(text):
    """Words that look like names or technologies: capitals mid-sentence, or symbols like C++."""
    out = []
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9+#./-]*", text):
        word = m.group(0).rstrip("./-")
        starts_sentence = m.start() == 0 or text[:m.start()].rstrip()[-1:] in ".!?:"
        if re.search(r"[+#0-9]", word) or re.search(r"[A-Z]", word[1:]) or (word[:1].isupper() and not starts_sentence):
            out.append(word)
    return out


def new_claims(original, updated, resume_text, missing_skills=()):
    """Reasons this wording claims more than the original. Empty means it passed."""
    problems = []
    if extra := _numbers(updated) - _numbers(original):
        problems.append("new number: " + ", ".join(sorted(extra)))
    if extra := (_words(updated) & NUMBER_WORDS) - _words(original):
        problems.append("new amount: " + ", ".join(sorted(extra)))
    if extra := (_words(updated) & SCOPE_WORDS) - _words(original):
        problems.append("bigger role: " + ", ".join(sorted(extra)))
    extra = [t for t in _named_terms(updated) if not _has(t, resume_text)]
    extra += [s for s in missing_skills if s and _has(s, updated) and not _has(s, resume_text)]
    if extra:
        problems.append("not in your resume: " + ", ".join(dict.fromkeys(extra)))
    return problems


def _ascii(t):
    for a, b in (("\u2013", "-"), ("\u2014", "-"), ("\u2018", "'"), ("\u2019", "'"), ("\u201c", '"'),
                 ("\u201d", '"'), ("\u2026", "..."), ("\u00a0", " "), ("\u2011", "-")):
        t = t.replace(a, b)
    return t


def suggest_changes(bullets, resume_text, job, match):
    if not bullets:
        return {"changes": [], "blocked": 0}
    listing = "\n".join(f"[{b['id']}] {b['text']}" for b in bullets)
    data = llm.ask_json(
        "You reword resume bullets. You never add facts.",
        "Reword bullets so relevant work is easier to spot for this job.\nRules:\n"
        "- Use only facts stated in that same bullet. No new numbers, tools, skills, results or responsibilities.\n"
        "- Do not make the person's role sound bigger.\n"
        "- Keep each bullet no longer than the original.\n"
        "- Leave out bullets that are fine as they are.\n"
        f"Job: {job.get('title')} at {job.get('company')}\nListing: {job.get('snippet', '')[:1500]}\n\n"
        f"Bullets:\n{listing}\n\n"
        'Format: {"changes":[{"id":0,"updated":"...","reason":"short reason"}]}')
    by_id, changes, blocked = {b["id"]: b for b in bullets}, {}, 0
    for c in data.get("changes") or []:
        if not isinstance(c, dict) or c.get("id") not in by_id:
            continue
        original = by_id[c["id"]]["text"]
        updated = _ascii(str(c.get("updated") or "")).strip().lstrip(BULLETS + " ")
        if not updated or updated == original:
            continue
        if new_claims(original, updated, resume_text, match.get("missing_skills") or []):
            blocked += 1
            continue
        changes[c["id"]] = {"id": c["id"], "original": original, "updated": updated,
                            "reason": str(c.get("reason") or "")[:200]}
    return {"changes": list(changes.values()), "blocked": blocked}


# ── Writing approved changes ────────────────────────────────
def _embedded_font(doc, page, name, text):
    import pymupdf as fitz
    for xref, _ext, _type, base, *_ in page.get_fonts():
        if base.split("+")[-1] == name.split("+")[-1]:
            try:
                data = doc.extract_font(xref)[3]
                if not data:        # a standard font that isn't stored in the file
                    return None
                font = fitz.Font(fontbuffer=data)
                if all(c == " " or font.has_glyph(ord(c)) for c in text):
                    return font
            except Exception:
                return None
    return None


def _standard_font(flags):
    import pymupdf as fitz
    bold, serif = bool(flags & 16), bool(flags & 4)
    return fitz.Font(("tibo" if bold else "tiro") if serif else ("hebo" if bold else "helv"))


def _wrap(text, font, size, width):
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and font.text_length(trial, size) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def apply_changes(pdf_path, bullets, accepted, out_path):
    """Write approved wording at the original positions. Returns ids that did not fit."""
    import pymupdf as fitz
    by_id = {b["id"]: b for b in bullets}
    for use_embedded in (True, False):
        doc, plans, skipped = fitz.open(pdf_path), [], []
        for cid, text in accepted.items():
            b = by_id[cid]
            page = doc[b["page"]]
            font = (use_embedded and _embedded_font(doc, page, b["font"], text)) or _standard_font(b["flags"])
            width = b["right"] - b["x0"] + 1
            for scale in (1, 0.97, 0.94, 0.92):
                lines = _wrap(text, font, b["size"] * scale, width)
                if len(lines) <= len(b["rows"]) and all(
                        font.text_length(ln, b["size"] * scale) <= width for ln in lines):
                    plans.append((b, font, b["size"] * scale, lines))
                    break
            else:
                skipped.append(cid)
        for b, *_ in plans:
            page = doc[b["page"]]
            for r in b["rows"]:      # a thin band, so neighbouring lines are never touched
                mid, h = (r["top"] + r["bottom"]) / 2, (r["bottom"] - r["top"]) * 0.2
                page.add_redact_annot(fitz.Rect(r["x0"] + 0.5, mid - h, r["x1"], mid + h), fill=False)
        for number in {b["page"] for b, *_ in plans}:
            doc[number].apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=0)
        for b, font, size, lines in plans:
            page, c = doc[b["page"]], b["color"]
            writer = fitz.TextWriter(page.rect, color=((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255))
            for row, line in zip(b["rows"], lines):
                writer.append((b["x0"], row["y"]), line, font=font, fontsize=size)
            writer.write_text(page)
        doc.save(str(out_path), garbage=4, deflate=True)
        doc.close()
        check = fitz.open(str(out_path))
        got = re.sub(r"\s+", "", "".join(p.get_text() for p in check))
        check.close()
        if all(re.sub(r"\s+", "", "".join(lines)) in got for *_, lines in plans):
            return skipped
    raise RuntimeError("The edited PDF did not read back correctly, so your original resume was kept.")


# ── Matching, cover letter, study plan ──────────────────────
def match_job(resume, job):
    exp = resume.get("experience") or [{}]
    data = llm.ask_json(
        "You compare a resume with a job listing, objectively.",
        f"Skills: {', '.join(resume.get('skills', [])[:40])}\nYears: {resume.get('total_experience_years')}\n"
        f"Recent role: {exp[0].get('title', '')}\nSummary: {resume.get('summary', '')}\n\n"
        f"Job: {job.get('title')} at {job.get('company')}\n{job.get('snippet', '')[:3000]}\n\n"
        'Format: {"match_score":0-100,"verdict":"Strong Match|Good Match|Partial Match|Weak Match",'
        '"matched_skills":[],"missing_skills":[]}')
    for k in ("matched_skills", "missing_skills"):
        data[k] = [str(s) for s in data.get(k) or []]
    return data


def cover_letter(resume, resume_text, job, match):
    text = _ascii(llm.ask(
        "You write short, specific cover letters using only facts from the resume.",
        f"Write a cover letter of three short paragraphs for {resume.get('name')}.\n"
        f"Job: {job.get('title')} at {job.get('company')}\nListing: {job.get('snippet', '')[:1500]}\n\n"
        f"Resume:\n{resume_text[:7000]}\n\n"
        "Use no fact, number or skill that is not in the resume. Do not claim skills the job wants but the "
        "resume lacks. Start with 'Dear Hiring Manager,' and end with the name. Plain text only."))
    return text, cover_warnings(text, resume_text, job)


def cover_warnings(text, resume_text, job):
    known = " ".join([resume_text, job.get("title") or "", job.get("company") or "", job.get("snippet") or "",
                      "Dear Hiring Manager I Sincerely Best Regards Kind Yours Thank"])
    from_job = f"{job.get('title')} {job.get('company')}"
    warnings = [f"The number {n} is not in your resume." for n in sorted(_numbers(text) - _numbers(resume_text))]
    for t in dict.fromkeys(_named_terms(text)):
        if not _has(t, known):
            warnings.append(f"“{t}” is not in your resume or the listing.")
        elif re.search(r"[+#0-9]|.[A-Z]", t) and not _has(t, resume_text) and not _has(t, from_job):
            warnings.append(f"“{t}” is in the listing but not in your resume.")
    return warnings[:8]


def save_cover_pdf(text, path: Path):
    from xml.sax.saxutils import escape
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate
    style = ParagraphStyle("body", fontName="Helvetica", fontSize=11, leading=16, spaceAfter=11)
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=64, rightMargin=64, topMargin=64, bottomMargin=64).build(
        [Paragraph(escape(p.strip()).replace("\n", "<br/>"), style)
         for p in re.split(r"\n\s*\n", _ascii(text)) if p.strip()])


def study_plan(resume, job):
    data = llm.ask_json(
        "You are a career coach who writes focused study plans.",
        f"Job: {job.get('title')} at {job.get('company')}\nListing: {job.get('snippet', '')[:2000]}\n"
        f"Candidate skills: {', '.join(resume.get('skills', [])[:40])}\n\n"
        "Say about the company only what the listing says.\n"
        'Format: {"study_plan":[{"rank":1,"topic":"","why":"","resources":["",""],"priority":"high|medium|low"}],'
        '"company_overview":"","role_highlights":[""],"missing_skills_to_learn":[""]}')
    data["study_plan"] = [i for i in data.get("study_plan") or [] if isinstance(i, dict)][:8]
    return data
