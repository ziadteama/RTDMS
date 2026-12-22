"""results.md -> results.docx (Word copy for the supervisor). Handles the subset of Markdown that
make_results.py writes: headings, paragraphs with **bold** / *italic* / `code`, bullet lists,
block quotes, pipe tables and ![image](path) lines.

python md_to_docx.py   (needs python-docx)
"""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Cm, Pt

HERE = Path(__file__).resolve().parent
TOKEN = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def runs(par, text, size=None):
    for part in TOKEN.split(text):
        if not part:
            continue
        if part.startswith("**"):
            r = par.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`"):
            r = par.add_run(part[1:-1])
            r.font.name = "Consolas"
        elif part.startswith("["):
            r = par.add_run(re.match(r"\[([^\]]+)\]", part).group(1))
        elif part.startswith("*"):
            r = par.add_run(part[1:-1])
            r.italic = True
        else:
            r = par.add_run(part.replace("\\\\", "\\"))
        if size:
            r.font.size = Pt(size)


def table(doc, lines):
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines
            if not re.fullmatch(r"\|?(\s*-+\s*\|)+\s*-*\s*\|?", ln.strip())]
    n = max(len(r) for r in rows)
    t = doc.add_table(rows=len(rows), cols=n)
    t.style = "Light Grid Accent 1"
    size = 7 if n > 9 else 8
    for i, r in enumerate(rows):
        for j in range(n):
            cell = t.cell(i, j)
            cell.text = ""
            runs(cell.paragraphs[0], r[j] if j < len(r) else "", size)
            if i == 0:
                for run in cell.paragraphs[0].runs:
                    run.bold = True
    doc.add_paragraph()


def main():
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.5))
    doc.styles["Normal"].font.size = Pt(10)
    lines = (HERE / "results.md").read_text(encoding="utf8").split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            table(doc, lines[i:j])
            i = j
            continue
        m = re.match(r"(#+) (.*)", ln)
        img = re.match(r"!\[[^\]]*\]\(([^)]+)\)", ln.strip())
        if m:
            doc.add_heading(m.group(2), level=min(len(m.group(1)), 4))
        elif img:
            p = HERE / img.group(1)
            if p.exists():
                doc.add_picture(str(p), width=Cm(24))
        elif ln.startswith("- "):
            runs(doc.add_paragraph(style="List Bullet"), ln[2:])
        elif ln.startswith("> "):
            runs(doc.add_paragraph(style="Intense Quote"), ln[2:])
        elif ln.strip():
            runs(doc.add_paragraph(), ln)
        i += 1
    doc.save(HERE / "results.docx")
    print("wrote results.docx")


if __name__ == "__main__":
    main()
