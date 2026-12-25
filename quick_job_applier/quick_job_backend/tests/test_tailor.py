import pymupdf as fitz
import pytest

import tailor
from sample import make_resume

RESUME = "Python PostgreSQL Airflow Docker 2,000 checkout Singapore"
OLD = "Helped move batch jobs to Airflow and wrote the runbooks"


@pytest.mark.parametrize("new", [
    "Helped move batch jobs to Airflow, cutting run time by 40%",
    "Led the move of batch jobs to Airflow and wrote the runbooks",
    "Helped move batch jobs to Airflow and Kubernetes",
    "Helped move thousands of batch jobs to Airflow",
    "Helped move batch jobs to Airflow using machine learning",
])
def test_invented_claims_are_blocked(new):
    assert tailor.new_claims(OLD, new, RESUME, ["machine learning"])


def test_plain_rewording_passes():
    assert tailor.new_claims(OLD, "Wrote runbooks and helped move batch jobs to Airflow", RESUME) == []


def test_only_approved_bullets_change(tmp_path):
    src, out = tmp_path / "r.pdf", tmp_path / "o.pdf"
    make_resume(src)
    bullets = tailor.extract_bullets(src)
    assert len(bullets) == 3 and bullets[0]["text"].endswith("for the checkout team")
    new = "Wrote runbooks and helped move batch jobs to Airflow"
    assert tailor.apply_changes(src, bullets, {1: new}, out) == []
    before, after = fitz.open(src)[0].get_text(), fitz.open(out)[0].get_text()
    assert new in after and OLD not in after
    norm = lambda t: sorted(t.split())
    assert norm(before.replace(OLD, "")) == norm(after.replace(new, ""))


def test_text_that_does_not_fit_is_left_alone(tmp_path):
    src, out = tmp_path / "r.pdf", tmp_path / "o.pdf"
    make_resume(src)
    bullets = tailor.extract_bullets(src)
    assert tailor.apply_changes(src, bullets, {1: "word " * 60}, out) == [1]
    assert OLD in fitz.open(out)[0].get_text()


def test_cover_letter_flags_unsupported_claims():
    job = {"title": "Engineer", "company": "Acme", "snippet": "Needs Kubernetes"}
    w = " ".join(tailor.cover_warnings("Dear Hiring Manager, I have 12 years with AWS at Acme.", RESUME, job))
    assert "12" in w and "AWS" in w and "Acme" not in w


def fonts_of(pdf, text):
    return {s["font"].split("+")[-1] for b in fitz.open(pdf)[0].get_text("dict")["blocks"]
            for l in b.get("lines", []) for s in l["spans"] if text in s["text"]}


def test_new_wording_keeps_a_matching_font(tmp_path):
    src, out = tmp_path / "r.pdf", tmp_path / "o.pdf"
    make_resume(src)
    tailor.apply_changes(src, tailor.extract_bullets(src), {1: "Wrote runbooks and helped move batch jobs"}, out)
    assert all("Helvetica" in f or "Nimbus" in f for f in fonts_of(out, "Wrote runbooks"))


def test_embedded_fonts_give_readable_text(tmp_path):
    import reportlab
    from pathlib import Path
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    folder = Path(reportlab.__file__).parent / "fonts"
    pdfmetrics.registerFont(TTFont("Vera", folder / "Vera.ttf"))
    pdfmetrics.registerFont(TTFont("VeraBd", folder / "VeraBd.ttf"))
    src, out = tmp_path / "r.pdf", tmp_path / "o.pdf"
    make_resume(src, ("Vera", "VeraBd"))
    new = "Wrote runbooks and helped move batch jobs"
    tailor.apply_changes(src, tailor.extract_bullets(src), {1: new}, out)
    assert new in fitz.open(out)[0].get_text() and fonts_of(out, "Wrote runbooks")
