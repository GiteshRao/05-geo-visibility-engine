"""Render an interactive offline dashboard without running any collectors."""
from app.dashboard import snapshot, templates
from app.assessment_pdf import render
from app.db import SessionLocal
from app.exports import OUTPUT_DIR


def main():
    with SessionLocal() as db:
        data = snapshot(db)
        html = templates.get_template("dashboard.html").render(data=data, offline=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "Pilgrim-GEO-Assessment.pdf").write_bytes(render(data["executive"]))
    (OUTPUT_DIR / "dashboard.html").write_text(html, encoding="utf8")


if __name__ == "__main__":
    main()
