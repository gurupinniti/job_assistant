"""A made-up resume with wrapped bullets, used by the tests."""
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

BULLETS = [
    ["Built payment services in Python and PostgreSQL that handle 2,000 requests", "per second for the checkout team"],
    ["Helped move batch jobs to Airflow and wrote the runbooks"],
    ["Reviewed pull requests and fixed flaky tests in the release pipeline"],
]


def make_resume(path, fonts=("Helvetica", "Helvetica-Bold")):
    regular, bold = fonts
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 780
    def line(text, x=60, font=None, size=10.5, step=15):
        nonlocal y
        c.setFont(font or regular, size)
        c.drawString(x, y, text)
        y -= step
    line("Priya Example", font=bold, size=18, step=24)
    line("priya@example.com | +65 9123 4567 | Singapore", step=26)
    line("WORK EXPERIENCE", font=bold, size=12, step=20)
    line("Software Engineer, Sample Pte Ltd (2020 - 2025)", font=bold)
    for rows in BULLETS:
        c.setFont(regular, 10.5)
        c.drawString(66, y, "\u2022")
        for r in rows:
            line(r, x=78, step=13)
        y -= 3
    y -= 10
    line("SKILLS", font=bold, size=12, step=20)
    line("Python, PostgreSQL, Airflow, Docker")
    c.save()
