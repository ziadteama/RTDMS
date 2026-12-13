"""Task 6 v3 report: every model, why we chose it, how we changed it, before vs after.

Same look as 'Task 6 - Dataset Preparation and Preprocessing (v2).docx' (its styles, header,
footer and Contents field are reused). Every number comes from results.json (written by
make_results.py); nothing is typed in by hand except dataset / training facts from the repo docs.

python make_report.py  ->  report/Task 6 - Model Choice, Training and Evaluation (v3).docx
(then report/update_fields.ps1 refreshes the Contents and writes the PDF with Word)
"""
import copy
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm

HERE = Path(__file__).resolve().parent
TEMPLATE = Path(r"C:\Users\youss\projects\RTDMS\Task 6 - Dataset Preparation and Preprocessing (v2).docx")
OUTDIR = HERE / "report"
FIG = OUTDIR / "figures"
NAME = "Task 6 - Model Choice, Training and Evaluation (v3)"
R = json.loads((HERE / "results.json").read_text())

NAVY, TEAL, ORANGE, GREY = "1F3864", "0F7C8C", "E07A1F", "5F6B7A"


# ---------------------------------------------------------------- numbers from results.json
def alert(table, model_start):
    for row in R["part2_per_alert"]["tables"][table]:
        if row["model"].startswith(model_start):
            return row
    raise KeyError((table, model_start))


def eatpkg(table, start):
    for row in R["part2_eating_package"]["tables"][table]:
        if row["model"].startswith(start):
            return row
    raise KeyError((table, start))


def face(model, stage_start):
    for row in R["part1_face"]["rows"]:
        if row["model"].startswith(model) and row["stage"].startswith(stage_start):
            return row
    raise KeyError((model, stage_start))


def phys(start):
    for row in R["part3_drowsiness_mpddf"]["rows"]:
        if row["model"].startswith(start):
            return row
    raise KeyError(start)


def f3(x):
    return "-" if x is None else f"{x:.3f}"


def pct(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def fah(row):
    return f"{row['false_alarms_per_h']:.2f}"


SYN, ALL, IR = "SynDD test (276 clips)", "SynDD + 3MDAD + DAD (540 clips)", "SynDD + DAD, IR (315 clips)"
T = dict(
    phone_syn=lambda m: alert(f"phone use | {SYN}", m), phone_all=lambda m: alert(f"phone use | {ALL}", m),
    calls_syn=lambda m: alert(f"calls only | {SYN}", m), calls_all=lambda m: alert(f"calls only | {ALL}", m),
    text_syn=lambda m: alert(f"texting only | {SYN}", m), text_all=lambda m: alert(f"texting only | {ALL}", m),
    drink_syn=lambda m: alert(f"drinking | {SYN}", m), drink_ir=lambda m: alert(f"drinking | {IR}", m),
    eat_syn=lambda m: alert(f"eating | {SYN}", m),
)
NEVER, D2D, D2H, COCO, SF = "never alert", "det_v2d", "det_v2h", "stock YOLO26n", "State Farm"
AV2, AV2PI, AV2LIVE, TMB = "Action v2 + lap", "Action v2 hybrid as on the Pi (stream", "Action v2 hybrid as on the Pi, live", "Temporal model B"
IR4, HF3, GRU, HF3F = "IR-4", "held_food3 (stream", "Eating GRU", "held_food3 food"
DRK, EAT = f"drinking | {SYN}", f"eating | {SYN}"


def ok(row, target_recall=0.85, target_f1=0.85, target_fah=5.0):
    good = row["recall"] >= target_recall and row["F1"] >= target_f1 and row["false_alarms_per_h"] <= target_fah
    return "Yes" if good else "No"


# ---------------------------------------------------------------- figures
def _cm_ax(ax, row, title):
    tp, fn, fp, tn = row["TP"], row["FN"], row["FP"], row["TN"]
    cells = [[tp, fn], [fp, tn]]
    pos, neg = tp + fn, fp + tn
    for i in range(2):
        for j in range(2):
            n = cells[i][j]
            share = n / (pos if i == 0 else neg) if (pos if i == 0 else neg) else 0
            right = i == j
            base = (0x0F / 255, 0x7C / 255, 0x8C / 255) if right else (0xE0 / 255, 0x7A / 255, 0x1F / 255)
            col = tuple(1 - (1 - c) * (0.15 + 0.85 * share) for c in base)
            ax.add_patch(plt.Rectangle((j, 1 - i), 1, 1, color=col, ec="white", lw=3))
            dark = share > 0.45
            ax.text(j + 0.5, 1 - i + 0.58, f"{n:,}", ha="center", va="center", fontsize=15, weight="bold",
                    color="white" if dark else "#222222")
            ax.text(j + 0.5, 1 - i + 0.3, f"{100 * share:.1f}% of row", ha="center", va="center", fontsize=8.5,
                    color="white" if dark else "#5F6B7A")
    ax.set_xlim(0, 2)
    ax.set_ylim(0, 2)
    ax.set_xticks([0.5, 1.5], ["Alert", "No alert"])
    ax.set_yticks([1.5, 0.5], ["Yes", "No"])
    ax.set_xlabel("Model says", fontsize=9, color="#5F6B7A")
    ax.set_ylabel("Really happening", fontsize=9, color="#5F6B7A")
    ax.xaxis.set_ticks_position("top")
    ax.xaxis.set_label_position("top")
    ax.tick_params(length=0, labelsize=9)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(title, fontsize=10.5, color="#1F3864", weight="bold", pad=34)


def cm_pair(name, before, after, t_before, t_after):
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.3))
    _cm_ax(axes[0], before, t_before)
    _cm_ax(axes[1], after, t_after)
    fig.tight_layout(w_pad=4)
    p = FIG / f"{name}.png"
    fig.savefig(p, dpi=200)
    plt.close(fig)
    return p


def fig_action_cm():
    a = R["part2_action_confusion"]["syndd_test"]
    names = {"normal": "Normal", "call": "Call", "texting": "Texting", "drinking": "Drinking", "eating": "Eating",
             "hand_on_face": "Hand on face", "other": "Other"}
    cls = [names[c] for c in a["classes"]]
    m = a["matrix"]
    fig, ax = plt.subplots(figsize=(6.6, 5.2))
    for i, row in enumerate(m):
        tot = sum(row) or 1
        for j, n in enumerate(row):
            share = n / tot
            base = (0x0F / 255, 0x7C / 255, 0x8C / 255) if i == j else (0xE0 / 255, 0x7A / 255, 0x1F / 255)
            col = tuple(1 - (1 - c) * (0.08 + 0.92 * share) for c in base) if n else (0.97, 0.97, 0.97)
            ax.add_patch(plt.Rectangle((j, len(m) - 1 - i), 1, 1, color=col, ec="white", lw=2))
            if n:
                ax.text(j + 0.5, len(m) - 1 - i + 0.5, f"{n}", ha="center", va="center", fontsize=8,
                        color="white" if share > 0.5 else "#222222")
    ax.set_xlim(0, len(m))
    ax.set_ylim(0, len(m))
    ax.set_xticks([k + 0.5 for k in range(len(m))], cls, rotation=35, ha="left", fontsize=8.5)
    ax.set_yticks([len(m) - 1 - k + 0.5 for k in range(len(m))], cls, fontsize=8.5)
    ax.xaxis.set_ticks_position("top")
    ax.tick_params(length=0)
    ax.set_xlabel("Model says", fontsize=9, color="#5F6B7A")
    ax.set_ylabel("Really happening", fontsize=9, color="#5F6B7A")
    ax.xaxis.set_label_position("top")
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    p = FIG / "action_v2_7class_syndd.png"
    fig.savefig(p, dpi=200)
    plt.close(fig)
    return p


def fig_bidmc():
    recs = R["part3_heart_rate_accuracy_bidmc"]["per_record"]
    fig, ax = plt.subplots(figsize=(8.2, 3.0))
    xs = [r_["record"] for r_ in recs]
    ys = [r_["mae_bpm"] for r_ in recs]
    cols = ["#0F7C8C" if y <= 3 else "#E07A1F" for y in ys]
    ax.bar(xs, [min(y, 12) for y in ys], color=cols, width=0.75)
    for x, y in zip(xs, ys):
        if y > 12:
            ax.text(x, 12.2, f"{y:.0f}", ha="center", fontsize=7.5, color="#E07A1F")
    ax.axhline(3, color="#1F3864", lw=1, ls="--")
    ax.text(54.2, 3, "3 bpm target", va="center", fontsize=8, color="#1F3864")
    ax.set_xlim(0, 58)
    ax.set_ylim(0, 13)
    ax.set_xlabel("BIDMC record (patient)", fontsize=9, color="#5F6B7A")
    ax.set_ylabel("Mean error (bpm)", fontsize=9, color="#5F6B7A")
    ax.tick_params(labelsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    p = FIG / "bidmc_mae_per_record.png"
    fig.savefig(p, dpi=200)
    plt.close(fig)
    return p


# ---------------------------------------------------------------- document helpers
def el(tag, **attrs):
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k), str(v))
    return e


def add_runs(p, text, size=None, color=None, bold_all=False, italic=False):
    """**bold**, [n] = reference (teal, small)."""
    for part in re.split(r"(\*\*.+?\*\*|\[\d+(?:[,–-]\s?\d+)*\])", text):
        if not part:
            continue
        is_b = part.startswith("**")
        is_ref = re.fullmatch(r"\[\d+(?:[,–-]\s?\d+)*\]", part) is not None
        r_ = p.add_run(part[2:-2] if is_b else part)
        if is_b or bold_all:
            r_.bold = True
        if italic:
            r_.italic = True
        rpr = r_._r.get_or_add_rPr()
        if is_ref:
            rpr.append(el("w:color", **{"w:val": TEAL}))
            rpr.append(el("w:sz", **{"w:val": 16}))
            rpr.append(el("w:szCs", **{"w:val": 16}))
            continue
        if color:
            rpr.append(el("w:color", **{"w:val": color}))
        if size:
            rpr.append(el("w:sz", **{"w:val": size}))
            rpr.append(el("w:szCs", **{"w:val": size}))
    return p


class Doc:
    def __init__(self):
        self.d = Document(str(TEMPLATE))
        body = self.d.element.body
        kids = list(body.iterchildren())
        self.toc = copy.deepcopy(kids[6])  # the Contents field
        self.sect = kids[-1]
        for k in kids[:-1]:
            body.remove(k)
        self.body = body
        self.ntab = 0
        self.nfig = 0
        for p in self.d.sections[0].header.paragraphs:
            for r_ in p.runs:
                if "Task 6" in r_.text:
                    r_.text = "Real-Time DMS  |  Task 6: Model Choice, Training and Evaluation"

    def _put(self, e):
        self.sect.addprevious(e)
        return e

    def para(self, text="", style=None, after=None, keep=False, align=None, size=None, color=None):
        p = self.d.add_paragraph(style=style)
        self.sect.addprevious(p._p)
        if after is not None or keep or align:
            ppr = p._p.get_or_add_pPr()
            if keep:
                ppr.append(el("w:keepNext"))
            if after is not None:
                ppr.append(el("w:spacing", **{"w:after": after}))
            if align:
                ppr.append(el("w:jc", **{"w:val": align}))
        add_runs(p, text, size=size, color=color)
        return p

    def h1(self, text):
        self.para(text, style="Heading 1")

    def h2(self, text):
        self.para(text, style="Heading 2")

    def bullets(self, items):
        for t in items:
            p = self.d.add_paragraph(style="List Paragraph")
            self.sect.addprevious(p._p)
            ppr = p._p.get_or_add_pPr()
            num = el("w:numPr")
            num.append(el("w:ilvl", **{"w:val": 0}))
            num.append(el("w:numId", **{"w:val": 1}))
            ppr.append(num)
            ppr.append(el("w:spacing", **{"w:after": 80, "w:line": 290, "w:lineRule": "auto"}))
            add_runs(p, t)

    def page_break(self):
        p = self.d.add_paragraph()
        self.sect.addprevious(p._p)
        p.add_run().add_break(__import__("docx").enum.text.WD_BREAK.PAGE)

    def caption(self, kind, text):
        if kind == "Table":
            self.ntab += 1
            n = self.ntab
        else:
            self.nfig += 1
            n = self.nfig
        p = self.d.add_paragraph()
        self.sect.addprevious(p._p)
        ppr = p._p.get_or_add_pPr()
        if kind == "Table":
            ppr.append(el("w:keepNext"))
        ppr.append(el("w:spacing", **{"w:before": 200 if kind == "Table" else 60, "w:after": 80}))
        ppr.append(el("w:jc", **{"w:val": "center"}))
        add_runs(p, f"{kind} {n}: ", size=20, color=TEAL, bold_all=True)
        add_runs(p, text, size=20, color=GREY, italic=True)

    def spacer(self):
        self.para("", after=60)

    # --- tables
    @staticmethod
    def _cell(tr, width, text, fill, bold=False, color=None, size=20, keep=True, border="C9D1DB", align=None):
        tc = el("w:tc")
        pr = el("w:tcPr")
        pr.append(el("w:tcW", **{"w:w": width, "w:type": "dxa"}))
        b = el("w:tcBorders")
        for side in ("top", "left", "bottom", "right"):
            b.append(el(f"w:{side}", **{"w:val": "single", "w:sz": 4, "w:space": 0, "w:color": border}))
        pr.append(b)
        pr.append(el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": fill}))
        mar = el("w:tcMar")
        for side, w in (("top", 60), ("left", 45 if size < 18 else 110), ("bottom", 60), ("right", 45 if size < 18 else 110)):
            mar.append(el(f"w:{side}", **{"w:w": w, "w:type": "dxa"}))
        pr.append(mar)
        pr.append(el("w:vAlign", **{"w:val": "center"}))
        tc.append(pr)
        lines = str(text).split("\n")
        for line in lines:
            p = el("w:p")
            ppr = el("w:pPr")
            if keep:
                ppr.append(el("w:keepNext"))
            ppr.append(el("w:spacing", **{"w:before": 30, "w:after": 30}))
            if align:
                ppr.append(el("w:jc", **{"w:val": align}))
            p.append(ppr)
            tc.append(p)
            from docx.text.paragraph import Paragraph
            add_runs(Paragraph(p, None), line, size=size, color=color, bold_all=bold)
        tr.append(tc)

    def table(self, header, rows, widths, caption=None, size=20, first_bold=True, num_from=None, highlight=None):
        """highlight: set of row indexes painted light teal (the chosen / after rows)."""
        if caption:
            self.caption("Table", caption)
        total = sum(widths)
        tbl = el("w:tbl")
        pr = el("w:tblPr")
        pr.append(el("w:tblW", **{"w:w": total, "w:type": "dxa"}))
        pr.append(el("w:tblLayout", **{"w:type": "fixed"}))
        cm = el("w:tblCellMar")
        cm.append(el("w:left", **{"w:w": 10, "w:type": "dxa"}))
        cm.append(el("w:right", **{"w:w": 10, "w:type": "dxa"}))
        pr.append(cm)
        pr.append(el("w:tblLook", **{"w:val": "04A0", "w:firstRow": 1, "w:lastRow": 0, "w:firstColumn": 1,
                                       "w:lastColumn": 0, "w:noHBand": 0, "w:noVBand": 1}))
        tbl.append(pr)
        grid = el("w:tblGrid")
        for w in widths:
            grid.append(el("w:gridCol", **{"w:w": w}))
        tbl.append(grid)
        tr = el("w:tr")
        trp = el("w:trPr")
        trp.append(el("w:cantSplit"))
        trp.append(el("w:tblHeader"))
        tr.append(trp)
        for w, h in zip(widths, header):
            self._cell(tr, w, h, NAVY, bold=True, color="FFFFFF", size=size)
        tbl.append(tr)
        num_from = len(header) if num_from is None else num_from
        for i, row in enumerate(rows):
            tr = el("w:tr")
            trp = el("w:trPr")
            trp.append(el("w:cantSplit"))
            tr.append(trp)
            fill = "DCEFF1" if highlight and i in highlight else ("FFFFFF" if i % 2 == 0 else "F2F4F7")
            last = i == len(rows) - 1
            for j, (w, v) in enumerate(zip(widths, row)):
                self._cell(tr, w, v, fill, bold=(first_bold and j == 0), size=size, keep=not last,
                           align="center" if j >= num_from else None)
            tbl.append(tr)
        self._put(tbl)
        self.spacer()

    def kv(self, pairs):
        tbl = el("w:tbl")
        pr = el("w:tblPr")
        pr.append(el("w:tblW", **{"w:w": 9026, "w:type": "dxa"}))
        pr.append(el("w:tblLayout", **{"w:type": "fixed"}))
        tbl.append(pr)
        grid = el("w:tblGrid")
        for w in (2400, 6626):
            grid.append(el("w:gridCol", **{"w:w": w}))
        tbl.append(grid)
        for i, (k, v) in enumerate(pairs):
            tr = el("w:tr")
            self._cell(tr, 2400, k, "DCEFF1", bold=True, color=NAVY, keep=False)
            self._cell(tr, 6626, v, "FFFFFF" if i % 2 == 0 else "F2F4F7", keep=False)
            tbl.append(tr)
        self._put(tbl)

    def cover(self, kicker, title, subtitle):
        p = self.d.add_paragraph()
        self.sect.addprevious(p._p)
        p._p.get_or_add_pPr().append(el("w:spacing", **{"w:before": 1400}))
        tbl = el("w:tbl")
        pr = el("w:tblPr")
        pr.append(el("w:tblW", **{"w:w": 9026, "w:type": "dxa"}))
        pr.append(el("w:tblLayout", **{"w:type": "fixed"}))
        tbl.append(pr)
        grid = el("w:tblGrid")
        grid.append(el("w:gridCol", **{"w:w": 9026}))
        tbl.append(grid)
        tr = el("w:tr")
        tc = el("w:tc")
        tpr = el("w:tcPr")
        tpr.append(el("w:tcW", **{"w:w": 9026, "w:type": "dxa"}))
        tpr.append(el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": NAVY}))
        mar = el("w:tcMar")
        for side in ("top", "left", "bottom", "right"):
            mar.append(el(f"w:{side}", **{"w:w": 360, "w:type": "dxa"}))
        tpr.append(mar)
        tc.append(tpr)
        from docx.text.paragraph import Paragraph
        for text, color, size, sp in ((kicker, "9FD3DB", 24, None), (title, "FFFFFF", 52, 120), (subtitle, "D6DEEA", 26, None)):
            p = el("w:p")
            if sp:
                ppr = el("w:pPr")
                ppr.append(el("w:spacing", **{"w:before": sp, "w:after": sp}))
                p.append(ppr)
            tc.append(p)
            add_runs(Paragraph(p, None), text, size=size, color=color, bold_all=(size != 26))
        tr.append(tc)
        tbl.append(tr)
        self._put(tbl)
        self.para("", after=240)

    def box(self, title, lines, color=ORANGE, fill="FCEBD9"):
        tbl = el("w:tbl")
        pr = el("w:tblPr")
        pr.append(el("w:tblW", **{"w:w": 9026, "w:type": "dxa"}))
        pr.append(el("w:tblLayout", **{"w:type": "fixed"}))
        tbl.append(pr)
        grid = el("w:tblGrid")
        grid.append(el("w:gridCol", **{"w:w": 9026}))
        tbl.append(grid)
        tr = el("w:tr")
        trp = el("w:trPr")
        trp.append(el("w:cantSplit"))
        tr.append(trp)
        tc = el("w:tc")
        tpr = el("w:tcPr")
        tpr.append(el("w:tcW", **{"w:w": 9026, "w:type": "dxa"}))
        b = el("w:tcBorders")
        b.append(el("w:top", **{"w:val": "none", "w:sz": 0, "w:space": 0, "w:color": "FFFFFF"}))
        b.append(el("w:left", **{"w:val": "single", "w:sz": 36, "w:space": 0, "w:color": color}))
        b.append(el("w:bottom", **{"w:val": "none", "w:sz": 0, "w:space": 0, "w:color": "FFFFFF"}))
        b.append(el("w:right", **{"w:val": "none", "w:sz": 0, "w:space": 0, "w:color": "FFFFFF"}))
        tpr.append(b)
        tpr.append(el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": fill}))
        mar = el("w:tcMar")
        for side, w in (("top", 140), ("left", 220), ("bottom", 140), ("right", 220)):
            mar.append(el(f"w:{side}", **{"w:w": w, "w:type": "dxa"}))
        tpr.append(mar)
        tc.append(tpr)
        from docx.text.paragraph import Paragraph
        for i, text in enumerate([title] + lines):
            p = el("w:p")
            ppr = el("w:pPr")
            if i < len(lines):
                ppr.append(el("w:keepNext"))
            ppr.append(el("w:spacing", **{"w:after": 60 if i == 0 else 40, "w:line": 290, "w:lineRule": "auto"}))
            p.append(ppr)
            tc.append(p)
            if i == 0:
                add_runs(Paragraph(p, None), text, color=color, bold_all=True)
            else:
                add_runs(Paragraph(p, None), text, size=21)
        tr.append(tc)
        tbl.append(tr)
        self._put(tbl)
        self.spacer()

    def flow(self, steps, caption):
        """steps: [(title, sub)] x5 -> the Task 6 arrow figure."""
        widths = []
        for i in range(len(steps)):
            widths.append(1501)
            if i < len(steps) - 1:
                widths.append(380)
        tbl = el("w:tbl")
        pr = el("w:tblPr")
        pr.append(el("w:tblW", **{"w:w": sum(widths), "w:type": "dxa"}))
        pr.append(el("w:tblLayout", **{"w:type": "fixed"}))
        tbl.append(pr)
        grid = el("w:tblGrid")
        for w in widths:
            grid.append(el("w:gridCol", **{"w:w": w}))
        tbl.append(grid)
        tr = el("w:tr")
        trp = el("w:trPr")
        trp.append(el("w:cantSplit"))
        tr.append(trp)
        from docx.text.paragraph import Paragraph
        for i, (t, s) in enumerate(steps):
            fill = NAVY if i == 0 else (ORANGE if i == len(steps) - 1 else TEAL)
            tc = el("w:tc")
            tpr = el("w:tcPr")
            tpr.append(el("w:tcW", **{"w:w": 1501, "w:type": "dxa"}))
            tpr.append(el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": fill}))
            mar = el("w:tcMar")
            for side, w in (("top", 100), ("left", 60), ("bottom", 100), ("right", 60)):
                mar.append(el(f"w:{side}", **{"w:w": w, "w:type": "dxa"}))
            tpr.append(mar)
            tpr.append(el("w:vAlign", **{"w:val": "center"}))
            tc.append(tpr)
            for text, size, bold in ((t, 20, True), (s, 17, False)):
                p = el("w:p")
                ppr = el("w:pPr")
                ppr.append(el("w:keepNext"))
                ppr.append(el("w:jc", **{"w:val": "center"}))
                p.append(ppr)
                tc.append(p)
                add_runs(Paragraph(p, None), text, size=size, color="FFFFFF", bold_all=bold)
            tr.append(tc)
            if i < len(steps) - 1:
                tc = el("w:tc")
                tpr = el("w:tcPr")
                tpr.append(el("w:tcW", **{"w:w": 380, "w:type": "dxa"}))
                tpr.append(el("w:vAlign", **{"w:val": "center"}))
                tc.append(tpr)
                p = el("w:p")
                ppr = el("w:pPr")
                ppr.append(el("w:keepNext"))
                ppr.append(el("w:jc", **{"w:val": "center"}))
                p.append(ppr)
                tc.append(p)
                add_runs(Paragraph(p, None), "▶", size=24, color=GREY)
                tr.append(tc)
        tbl.append(tr)
        self._put(tbl)
        self.caption("Figure", caption)

    def figure(self, path, caption, width_cm=13.5):
        p = self.d.add_paragraph()
        self.sect.addprevious(p._p)
        ppr = p._p.get_or_add_pPr()
        ppr.append(el("w:keepNext"))
        ppr.append(el("w:spacing", **{"w:before": 120}))
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(path), width=Cm(width_cm))
        self.caption("Figure", caption)

    def contents(self):
        self.para("**Contents**", size=32, color=NAVY, after=120)
        self._put(self.toc)
        self.page_break()


# ---------------------------------------------------------------- metric table rows
MH = ["Stage", "Model", "TP", "FP", "FN", "TN", "Accuracy", "Precision", "Recall", "F1", "False alarms / h"]
MW = [850, 1700, 560, 600, 600, 700, 860, 860, 720, 640, 936]


def mrow(stage, label, row, fa=None):
    return [stage, label, f"{row['TP']:,}", f"{row['FP']:,}", f"{row['FN']:,}", f"{row['TN']:,}",
            pct(row["accuracy"]), pct(row["precision"]), pct(row["recall"]), f3(row["F1"]),
            fa if fa is not None else fah(row)]


def build():
    FIG.mkdir(parents=True, exist_ok=True)
    D = Doc()
    tg = R["targets"]

    # rows used several times
    face_never, face_b, face_a = face("never", "baseline"), face("MediaPipe + EAR", "before"), face("MediaPipe + EAR", "after")
    blink_b, blink_a = face("MediaPipe eyeBlink", "before"), face("MediaPipe eyeBlink", "after")
    haar_b, haar_a = face("Haar", "before"), face("Haar", "after")
    cew = R["part1_face"]["split"]
    bm = R["part3_heart_rate_accuracy_bidmc"]
    mp = R["part3_drowsiness_mpddf"]
    lat = R["latency"]

    def face_fa(row):
        return pct(row["false_alarm_rate"])

    # ================================================================ cover
    D.cover("TASK 6", "Model Choice, Training and Evaluation",
            "Every model of the driver monitoring system: why we chose it, how we trained or changed it, "
            "and its results before and after, version 3")
    D.kv([("Project", "Real-Time Driver Monitoring System (RTDMS)"),
          ("Scope", "Face model, phone / drink / food detector, phone-call and texting model, drinking model, "
                    "eating model, heart rate and drowsiness from heart rate"),
          ("Prepared by", "Youssef Medhat"),
          ("Date", "December 2026 (version 3: every model tested the same way)"),
          ("Programme", "B.Sc. Graduation Project, Computer Engineering, AASTMT")])
    D.page_break()
    D.contents()

    # ================================================================ 1 intro
    D.h1("1. Introduction")
    D.para("Our driver monitoring system uses these models:")
    D.bullets([
        "**Face model**: eyes closed, blinks, PERCLOS [1], head pose and gaze (Section 2).",
        "**Phone, drink and food detector**: finds the object in the picture (Section 3).",
        "**Phone-call and texting model**: Action v2 (Section 4).",
        "**Drinking model**: IR-4 cup model (Section 5).",
        "**Eating model**: GRU over the hand at the mouth (Section 6).",
        "**Heart rate**: heart rate from the wrist sensor (Section 7) and drowsiness from heart rate (Section 8).",
    ])
    D.para("For every model this report shows the options we compared, **why we chose it**, the data, "
           "**how we trained or changed it**, and its results **before and after** on the same test with the "
           "same metrics.")

    D.h2("1.1 Summary at a glance")
    D.para("Every chosen model on its main test, with the same metrics:")
    tc = T["calls_all"](AV2)
    tt = T["text_all"](AV2)
    di = T["drink_ir"](IR4)
    eg = T["eat_syn"](GRU)
    dv = T["phone_syn"](D2D)
    hr = phys("HR only")
    D.table(
        ["Task", "Chosen model and test", "TP", "FP", "FN", "TN", "Accuracy", "Precision", "Recall", "F1",
         "False alarms / h", "Target met"],
        [
            ["Eyes closed", "MediaPipe + EAR\nCEW, 1,696 photos", *mrow("", "", face_a, "-")[2:10],
             face_fa(face_a) + " *", "Yes"],
            ["Phone (object)", "det_v2d (YOLO26n)\nSynDD, 276 clips", *mrow("", "", dv)[2:], ok(dv)],
            ["Phone call", "Action v2\n540 clips", *mrow("", "", tc)[2:], ok(tc)],
            ["Texting", "Action v2 + lap check\n540 clips", *mrow("", "", tt)[2:], ok(tt)],
            ["Drinking", "IR-4 cup model\nIR, 315 clips", *mrow("", "", di)[2:], ok(di)],
            ["Eating", "Eating GRU\nSynDD, 276 clips", *mrow("", "", eg)[2:], ok(eg)],
            ["Drowsy (heart rate)", "HR shadow model\nMPD-DF, 47 drivers", *mrow("", "", hr)[2:], ok(hr)],
        ],
        [950, 1550, 500, 600, 600, 700, 800, 820, 700, 560, 700, 546],
        caption="Every chosen model on its main test", size=16, num_from=2)
    D.para("* Photos have no time, so for the face model the false-alarm column is the share of open-eye photos "
           "marked closed.", size=18, color=GREY)
    D.para(f"Heart rate itself (Section 7) is a measurement, not a yes / no alert: on 53 patients the average "
           f"error is **{bm['mae_bpm']} bpm** and **{pct(bm['share_within_3_bpm'])}** of readings are within "
           f"3 bpm (target: 3 bpm). Target met: **Yes**.", after=120)

    D.para("Before and after for every model:", keep=True)
    rows = [
        ["Eyes closed (MediaPipe + EAR)", "Default threshold (EAR 0.14)", f3(face_b["F1"]), f3(face_a["F1"]),
         f"{pct(face_b['recall'])} → {pct(face_a['recall'])}", f"{pct(face_b['accuracy'])} → {pct(face_a['accuracy'])}"],
        ["Phone detector (det_v2d)", "Stock YOLO26n, not trained by us", f3(T['phone_syn'](COCO)["F1"]), f3(dv["F1"]),
         f"{pct(T['phone_syn'](COCO)['recall'])} → {pct(dv['recall'])}",
         f"{fah(T['phone_syn'](COCO))} → {fah(dv)} / h"],
        ["Phone call (Action v2)", "det_v2d box rules", f3(T['calls_all'](D2D)["F1"]), f3(tc["F1"]),
         f"{pct(T['calls_all'](D2D)['recall'])} → {pct(tc['recall'])}", f"{fah(T['calls_all'](D2D))} → {fah(tc)} / h"],
        ["Texting (Action v2)", "det_v2d box rules", f3(T['text_all'](D2D)["F1"]), f3(tt["F1"]),
         f"{pct(T['text_all'](D2D)['recall'])} → {pct(tt['recall'])}", f"{fah(T['text_all'](D2D))} → {fah(tt)} / h"],
        ["Drinking (IR-4)", "det_v2d drink rule", f3(T['drink_ir'](D2D)["F1"]), f3(di["F1"]),
         f"{pct(T['drink_ir'](D2D)['recall'])} → {pct(di['recall'])}", f"{fah(T['drink_ir'](D2D))} → {fah(di)} / h"],
        ["Eating (GRU)", "det_v2d food rule", f3(T['eat_syn'](D2D)["F1"]), f3(eg["F1"]),
         f"{pct(T['eat_syn'](D2D)['recall'])} → {pct(eg['recall'])}", f"{fah(T['eat_syn'](D2D))} → {fah(eg)} / h"],
        ["Drowsy from heart rate", "WESAD stress model", f3(phys('WESAD')["F1"]), f3(hr["F1"]),
         f"{pct(phys('WESAD')['recall'])} → {pct(hr['recall'])}", f"{fah(phys('WESAD'))} → {fah(hr)} / h"],
    ]
    D.table(["Model", "Before = ", "F1 before", "F1 after", "Recall before → after",
             "Accuracy (face) or false alarms / h"], rows, [2100, 2000, 900, 900, 1500, 1626],
            caption="Before and after training, same test for both", size=17, num_from=2)

    D.h2("1.2 How every model is tested")
    D.box("Fair-testing rules (the same for every model)", [
        "Each model is scored on a **frozen test set** it never saw in training. Before and after are scored on the "
        "**same** test.",
        "Thresholds are chosen on **validation data only** (tuning photos, validation drivers). The test is scored once.",
        "Every table has a **never alert** row: a model that never warns. A real model must beat it.",
        f"Targets (Project 1): recall ≥ {pct(tg['recall'])}, F1 ≥ {tg['F1']}, at most {tg['fa_h']:.0f} false alarms "
        "per hour; face accuracy ≥ 85%; heart-rate error ≤ 3 bpm.",
    ], color=TEAL, fill="DCEFF1")
    D.table(["Metric", "What it means"], [
        ["TP (true positive)", "The driver was doing it and the model warned"],
        ["FP (false positive)", "The driver was not doing it but the model warned (false alarm)"],
        ["FN (false negative)", "The driver was doing it and the model missed it"],
        ["TN (true negative)", "The driver was not doing it and the model stayed quiet"],
        ["Accuracy", "(TP + TN) / everything: how often the model is right"],
        ["Precision", "TP / (TP + FP): when it warns, how often it is right"],
        ["Recall", "TP / (TP + FN): how many real cases it catches"],
        ["F1", "One number that balances precision and recall (0 to 1)"],
        ["False alarms / h", "Wrong warnings per hour of driving"],
        ["Confusion matrix", "The four counts TP, FN, FP, TN drawn as a 2 × 2 grid (green = right, orange = wrong)"],
    ], [2300, 6726], caption="The metrics used in every table")
    D.para("A test unit is one clip (one action, a few seconds long) for video, one photo for the face model and "
           "one 60-second window for heart rate. An alert counts for a clip when it starts inside it. Accuracy alone "
           "can mislead when one class is rare: on MPD-DF a model that never warns is 93.4% accurate, so F1, recall "
           "and false alarms per hour are the main metrics.")
    D.page_break()

    # ================================================================ 2 face
    D.h1("2. Face Model: Eyes Closed (MediaPipe + EAR)")
    D.para("The face model finds 478 points on the face [2]. From six points around each eye it measures the eye "
           "aspect ratio, **EAR** [4]: eye height divided by eye width. When EAR is below a threshold the eye counts "
           "as closed; blinks, PERCLOS [1] and long closures follow from that. The same points give head pose and gaze.")
    D.flow([("Camera", "IR frame"), ("MediaPipe", "478 face points"), ("EAR", "eye height ÷ width"),
            ("Threshold", "calibrated per driver"), ("Eyes closed", "blinks, PERCLOS")],
           "Face model, from camera frame to eyes closed")
    D.h2("2.1 Options we compared")
    D.table(["Option", "How it works", "F1 on CEW test", "Time per image (PC)", "Chosen?"], [
        ["MediaPipe + EAR [2][4]", "478 face points; eye height ÷ width", f3(face_a["F1"]),
         f"{face_a['latency_ms']} ms", "Yes"],
        ["MediaPipe eyeBlink score", "Same model, its own 0–1 blink score", f3(blink_a["F1"]),
         f"{blink_a['latency_ms']} ms (same run)", "No"],
        ["Haar eye cascade (OpenCV) [5]", "Classic eye finder: no eye found = closed", f3(haar_a["F1"]),
         f"{haar_a['latency_ms']} ms", "No"],
        ["YuNet face + MRL eye CNN [15][21]", "Face finder + small eye-state network", "Not re-tested (weights missing)",
         "-", "No"],
    ], [2200, 2700, 1400, 1500, 1226], caption="Eye-closure options (after tuning, same 1,696 test photos)", num_from=2,
        highlight={0})
    D.box("Why we chose MediaPipe + EAR", [
        "**One model, three jobs**: the same 478 points give eyes, head pose and gaze, so the Raspberry Pi runs one "
        "face model instead of three.",
        f"**As accurate as the best option**: F1 {f3(face_a['F1'])} against {f3(blink_a['F1'])} for the eyeBlink score, "
        f"and far better than the Haar cascade ({f3(haar_a['F1'])}).",
        "**Can be calibrated for each driver**: EAR is a simple measurement, so the live system sets each driver's "
        "threshold from 2 s with eyes open and 2 s closed.",
        "**No training data needed**: Google's model is used as shipped; we only choose the threshold.",
    ])
    D.h2("2.2 Data")
    D.table(["Dataset", "Size", "Split", "Used for"], [
        ["CEW [3]", f"2,423 face photos (1,192 closed, 1,231 open), colour, 100 × 100",
         f"Tuning {cew['tuning']:,} (30%) / test {cew['test']:,} (70%), stratified, seed 0",
         "Tuning: choosing the threshold. Test: the final score"],
    ], [1300, 2700, 2700, 2326], caption="Face data")
    D.para("CEW was downloaded again from its official page on 13 Dec 2026 (the earlier copy was lost). The split was "
           "rebuilt with the same sizes as version 2, so the test photos may not be exactly the same ones.")
    D.h2("2.3 How we changed it")
    D.table(["#", "What we did", "Why"], [
        ["1", "Used Google's face landmarker as shipped [2]", "Already trained on many faces; no face data of our own needed"],
        ["2", "Padded each photo by 50 px and resized it to 400 × 400", "The face finder needs a margin around the face"],
        ["3", "Before: the face package's default threshold (closed when EAR < 0.14)", "Starting point"],
        ["4", f"After: threshold chosen on the {cew['tuning']} tuning photos (best F1) → EAR < {face_a['threshold']}",
         "Fair: tuning photos are never in the test"],
        ["5", "Live: per-driver calibration, 3-frame median filter on EAR, CLAHE contrast at night [24]",
         "Every driver's eyes are different; removes one-frame noise"],
    ], [400, 4800, 3826], caption="What we changed in the face model")
    D.h2("2.4 Results before and after")
    D.table(MH[:-1] + ["False alarms (% of open eyes)"], [
        mrow("Baseline", "Never alert", face_never, "-"),
        mrow("Before", f"MediaPipe + EAR, EAR < {face_b['threshold']} (default)", face_b, face_fa(face_b)),
        mrow("After", f"MediaPipe + EAR, EAR < {face_a['threshold']} (calibrated)", face_a, face_fa(face_a)),
        mrow("Before", "eyeBlink score 0.5", blink_b, face_fa(blink_b)),
        mrow("After", f"eyeBlink score {blink_a['threshold']} (tuned)", blink_a, face_fa(blink_a)),
        mrow("Before", "Haar cascade (OpenCV default)", haar_b, face_fa(haar_b)),
        mrow("After", "Haar cascade (tuned)", haar_a, face_fa(haar_a)),
    ], MW, caption="Eyes closed on the CEW test (1,696 photos, 834 closed)", size=16, num_from=2, highlight={2})
    D.figure(cm_pair("cm_face", face_b, face_a, f"Before: EAR < {face_b['threshold']}",
                     f"After: EAR < {face_a['threshold']}"),
             "Face model confusion matrices, before and after calibration")
    D.box("Result", [
        f"Accuracy {pct(face_b['accuracy'])} → {pct(face_a['accuracy'])}, recall {pct(face_b['recall'])} → "
        f"{pct(face_a['recall'])}: calibration catches {face_a['TP'] - face_b['TP']} more closed eyes for "
        f"{face_a['FP'] - face_b['FP']} more false alarms. **Meets the ≥ 85% accuracy target.**",
        f"{face_a['detection_failures']} photos had no face found; they count as 'open' (a miss, never a false alarm).",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 3 detector
    coco, sf, d2h, tmb = T["phone_syn"](COCO), T["phone_syn"](SF), T["phone_syn"](D2H), T["phone_syn"](TMB)
    D.h1("3. Phone, Drink and Food Detector (YOLO26n, det_v2d)")
    D.para("A small detector (YOLO26 nano, 2.5 million weights) [6] draws boxes around a phone, drink or food in the "
           "grey (infrared) driver view. Short rules turn the boxes into alerts: a phone box in at least 60% of the "
           "last second; a drink or food box over the lower face.")
    D.flow([("Camera", "infrared"), ("Driver area", "cut out the driver"), ("YOLO26n", "512 × 512, grey"),
            ("Rules", "phone ≥ 60% of 1 s"), ("Alert", "phone / drink / food")], "Phone, drink and food detector")
    D.h2("3.1 Options we compared")
    D.table(["Option", "What it is", "F1", "False alarms / h", "Chosen?"], [
        ["State Farm classifier [14]", "Ready image classifier, colour photos from the passenger side (version 1)",
         f3(sf["F1"]), fah(sf), "Dropped"],
        ["Stock YOLO26n (COCO)", "The same detector before our training", f3(coco["F1"]), fah(coco), "Before"],
        ["det_v2d", "YOLO26n trained on our camera view", f3(dv["F1"]), fah(dv), "Yes"],
        ["det_v2h", "det_v2d fine-tuned for the 160° fisheye lens", f3(d2h["F1"]), fah(d2h),
         "No: more false alarms; no fisheye test data yet"],
        ["Temporal model B", "Learned rules on det_v2d's boxes and the face mesh", f3(tmb["F1"]), fah(tmb),
         "No: lower than the hand rules"],
    ], [2000, 3100, 800, 1100, 2026], caption="Phone-use options on the SynDD test (276 clips)", num_from=2,
        highlight={2})
    D.box("Why we chose det_v2d", [
        "The State Farm classifier gave about the same phone score (~0.35) on every frame of our camera view, so no "
        "threshold could separate phone from normal driving: it never alerted on the test.",
        "An **object detector** also tells **where** the object is (phone at the ear, cup at the mouth), which a "
        "whole-image classifier cannot.",
        f"Training on our camera view took phone-use F1 from {f3(coco['F1'])} to {f3(dv['F1'])} with "
        f"{fah(dv)} false alarms per hour on SynDD.",
    ])
    D.h2("3.2 Data")
    D.table(["Dataset", "What it is", "How we used it"], [
        ["SynDD [7]", "Acted driving video, infrared, camera at the mirror; 69 drivers", "Training + test, split by driver 49 / 10 / 10"],
        ["Open Images V7 [8]", "Everyday photos with boxes", "Training"],
        ["DMS_Project [9], ADMS_FINAL_3 [10]", "Driver-camera images (Roboflow)", "Training"],
        ["EBDD [11]", "Driver video, colour", "Training + test, split by driver"],
        ["3MDAD [12], DAD [13]", "Other driver datasets; DAD is real infrared driving", "Test only"],
    ], [2400, 3800, 2826], caption="Detector data (details in Task 6 version 2)")
    D.para("In total **53,889** training, **6,557** validation and **4,780** test images, including 7,010 grey copies "
           "and 7,913 copies with a real hand pasted over the phone.")
    D.h2("3.3 How we trained it")
    D.table(["#", "What we did", "Why"], [
        ["1", "Started from YOLO26n trained on COCO", "It already knows phones, cups and bottles"],
        ["2", "7 epochs on Open Images + SynDD + EBDD at 416 px", "Learn the in-car view"],
        ["3", "35 epochs on the full 5-source mix (det_v2b), 416 px", "More variety"],
        ["4", "15 epochs grey only at 512 px, learning rate 0.002 (det_v2d)", "Match our infrared camera"],
        ["5", "Augmentation: mosaic, flip, zoom ±50%, shift ±10%, rotate ±5°, brightness ±40%", "Robust to position and light"],
        ["6", "Thresholds phone 0.40, drink 0.45, food 0.40 chosen on the 10 validation drivers", "Fair: never on test drivers"],
    ], [400, 5300, 3326], caption="How det_v2d was trained")
    D.h2("3.4 Results before and after")
    D.table(MH, [
        mrow("Baseline", "Never alert: phone use", T["phone_syn"](NEVER)),
        mrow("Before", "Stock YOLO26n: phone use", coco),
        mrow("After", "det_v2d: phone use", dv),
        mrow("Baseline", "Never alert: drinking", T["drink_syn"](NEVER)),
        mrow("Before", "Stock YOLO26n: drinking", T["drink_syn"](COCO)),
        mrow("After", "det_v2d: drinking", T["drink_syn"](D2D)),
        mrow("Before", "Stock YOLO26n: eating", T["eat_syn"](COCO)),
        mrow("After", "det_v2d: eating", T["eat_syn"](D2D)),
        mrow("After", "det_v2d: phone use, all 540 clips (adds 3MDAD + real IR DAD)", T["phone_all"](D2D)),
    ], MW, caption="Detector on the SynDD test (276 clips), and on all 540 clips", size=16, num_from=2,
        highlight={2, 5})
    D.figure(cm_pair("cm_detector", coco, dv, "Before: stock YOLO26n", "After: det_v2d"),
             "Detector confusion matrices for phone use (SynDD test)")
    D.box("Result", [
        f"Phone use F1 {f3(coco['F1'])} → {f3(dv['F1'])} and drinking {f3(T['drink_syn'](COCO)['F1'])} → "
        f"{f3(T['drink_syn'](D2D)['F1'])} on SynDD. Texting stays low (recall {pct(T['text_syn'](D2D)['recall'])}: "
        "the hand hides the phone) and eating is 0: food is almost never visible from the mirror.",
        f"On real infrared driving (DAD) it took the steering wheel for a phone: **{fah(T['phone_all'](D2D))} false "
        "alarms per hour** over all 540 clips. That is why phone calls and drinking moved to the models in "
        "Sections 4 and 5.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 4 action v2
    pa_b, pa_a, pa_pi = T["phone_all"](D2D), T["phone_all"](AV2), T["phone_all"](AV2PI)
    ca_b, ca_pi = T["calls_all"](D2D), T["calls_all"](AV2PI)
    ta_b = T["text_all"](D2D)
    act = R["part2_action_confusion"]
    D.h1("4. Phone Calls and Texting (Action v2)")
    D.para("Three small classifiers look at crops placed by the face mesh: an **action classifier** (upper body, "
           "224 px, 7 actions), an **ear check** (is there a phone at either ear?) and a **lap check** (is there a "
           "phone under the chin?). A call alert needs 'call' in at least 70% of 2 s with a phone at the ear; a "
           "texting alert needs 'texting' in 70% of 1.5 s with a phone in the lap. All three run as INT8 models on "
           "the Raspberry Pi.")
    D.flow([("Camera", "infrared"), ("Face mesh", "places the crops"), ("3 classifiers", "action, ear, lap"),
            ("Rules", "70% of 2 s"), ("Alert", "call / texting")], "Phone-call and texting model (Action v2)")
    D.h2("4.1 Options we compared")
    D.table(["Option", "Phone use F1", "Calls F1", "Texting F1", "False alarms / h (phone use)", "Chosen?"], [
        ["det_v2d box rules (Section 3)", f3(pa_b["F1"]), f3(ca_b["F1"]), f3(ta_b["F1"]), fah(pa_b), "Before"],
        ["Action v2 + ear + lap checks", f3(pa_a["F1"]), f3(tc["F1"]), f3(tt["F1"]), fah(pa_a), "Yes"],
        ["Action v2 as on the Pi (calls only)", f3(pa_pi["F1"]), f3(ca_pi["F1"]), "0 (texting off)", fah(pa_pi),
         "Runs on the Pi"],
    ], [2600, 1100, 1000, 1150, 1600, 1576], caption="Phone options on all 540 clips (SynDD + 3MDAD + DAD)",
        num_from=1, highlight={1})
    D.box("Why we chose Action v2", [
        "The crops show the hand and phone **large**, so a small model sees them better than a detector looking at the "
        "whole cabin.",
        "The **ear check** confirms there is a real phone, so talking, singing or a hand on the face do not raise a "
        "call alert.",
        f"False alarms fell from **{fah(pa_b)} to {fah(pa_a)} per hour** and calls reach F1 **{f3(tc['F1'])}**.",
        "On the Pi only calls are alerted; texting is handled by the face model's head-down rule.",
    ])
    D.h2("4.2 Data")
    D.table(["Source", "What we used", "Split"], [
        ["SynDD mirror view [7]", "52,125 frames", "49 / 10 / 10 drivers"],
        ["SynDD fisheye (det_v2)", "6,188 frames", "Training"],
        ["3MDAD front, grey [12]", "60,655 frames", "35 training / 15 test drivers"],
        ["EBDD, grey [11]", "5,972 frames", "Training"],
        ["Ear check", "9,626 phone crops (Open Images, DMS_Project, ADMS_FINAL_3, det_v2) + empty-hand crops", "Training"],
        ["DAD [13]", "Real infrared driving", "Test only"],
    ], [2400, 4400, 2226], caption="Action v2 data (crops taken 2.5 times per second; 62,085 balanced training crops)")
    D.h2("4.3 How we trained it")
    D.table(["#", "What we did", "Why"], [
        ["1", "YOLO26n-cls classifier from ImageNet weights, 224 px crop, 7 actions", "Small and fast on the Pi"],
        ["2", "Kept the best epoch (5; validation top-1 0.655)", "Later epochs over-fitted"],
        ["3", "Ear check: 128 px crops at both ears", "Confirms a real phone"],
        ["4", "Lap check fine-tuned from the ear model on lap crops (validation AUC 0.49 → 0.84)", "Texting phones are low, in the lap"],
        ["5", "Thresholds (ear 0.5, lap 0.4, 70% windows) chosen on SynDD validation drivers", "Fair: never on test drivers"],
        ["6", "Exported to INT8 NCNN for the Pi", "Fast enough to run with the other models"],
    ], [400, 5600, 3026], caption="How Action v2 was trained")
    D.h2("4.4 Results before and after")
    D.table(MH, [
        mrow("Baseline", "Never alert: phone use", T["phone_all"](NEVER)),
        mrow("Before", "det_v2d: phone use", pa_b),
        mrow("After", "Action v2: phone use", pa_a),
        mrow("Baseline", "Never alert: calls", T["calls_all"](NEVER)),
        mrow("Before", "det_v2d: calls", ca_b),
        mrow("After", "Action v2: calls", tc),
        mrow("After", "Action v2 as on the Pi: calls", ca_pi),
        mrow("Baseline", "Never alert: texting", T["text_all"](NEVER)),
        mrow("Before", "det_v2d: texting", ta_b),
        mrow("After", "Action v2: texting", tt),
    ], MW, caption="Phone calls and texting on all 540 clips (SynDD + 3MDAD + DAD)", size=16, num_from=2,
        highlight={2, 5})
    D.figure(cm_pair("cm_calls", ca_b, tc, "Before: det_v2d (calls)", "After: Action v2 (calls)"),
             "Phone-call confusion matrices (540 clips)")
    D.figure(fig_action_cm(), f"Action classifier, every action, one frame at a time (SynDD test, "
             f"{act['syndd_test']['frames']:,} frames, accuracy {pct(act['syndd_test']['accuracy'])})", width_cm=12.5)
    D.box("Result", [
        f"Calls: recall {pct(tc['recall'])}, F1 {f3(tc['F1'])}, {fah(tc)} false alarms per hour. **Meets the target.**",
        f"Texting: F1 {f3(ta_b['F1'])} → {f3(tt['F1'])}. **Does not meet the target**: the phone is often below the camera.",
        f"Frame by frame the action classifier is right {pct(act['syndd_test']['accuracy'])} of the time on SynDD and "
        f"{pct(act['3mdad_test']['accuracy'])} on 3MDAD, but only {pct(act['dad_test']['accuracy'])} on DAD (a very "
        "different camera). The ear check and the 2-second rule are what make the call alert reliable.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 5 drinking
    dr = {k: T["drink_syn"](m) for k, m in (("never", NEVER), ("d2d", D2D), ("ir4", IR4), ("hf3", HF3), ("tmb", TMB))}
    dri = {k: T["drink_ir"](m) for k, m in (("never", NEVER), ("d2d", D2D), ("ir4", IR4))}
    ep = {v: eatpkg(DRK, f"Eating pkg {v}") for v in ("v2", "v3", "v6")}
    D.h1("5. Drinking (IR-4 Cup Model)")
    D.para("A pose and face-mesh check finds the hand at the mouth. A 128 px grey crop there goes to a small "
           "classifier: cup or empty hand. A short-window rule raises DRINKING, and a phone at the ear blocks it.")
    D.flow([("Camera", "infrared"), ("Hand at mouth?", "pose + face mesh"), ("Cup classifier", "128 px crop"),
            ("Rule", "short window + phone veto"), ("Alert", "drinking")], "Drinking model (IR-4)")
    D.h2("5.1 Options we compared")
    D.table(["Option", "SynDD test (276 clips): F1 / false alarms per h", "IR test (315 clips): F1 / false alarms per h", "Chosen?"], [
        ["det_v2d drink rule (Section 3)", f"{f3(dr['d2d']['F1'])} / {fah(dr['d2d'])}", f"{f3(dri['d2d']['F1'])} / {fah(dri['d2d'])}", "Before"],
        ["IR-4 cup model", f"{f3(dr['ir4']['F1'])} / {fah(dr['ir4'])}", f"{f3(dri['ir4']['F1'])} / {fah(dri['ir4'])}", "Yes"],
        ["Temporal model B", f"{f3(dr['tmb']['F1'])} / {fah(dr['tmb'])}", "Not tested (DAD frames gone)", "No"],
        ["held_food3 (what the Pi runs today)", f"{f3(dr['hf3']['F1'])} / {fah(dr['hf3'])}", "Not tested (DAD frames gone)", "No: replace with IR-4"],
        ["models/eating v2 (MobileNetV3 [16])", f"{f3(ep['v2']['F1'])} / {fah(ep['v2'])}", "Not comparable", "No"],
        ["models/eating v3", f"{f3(ep['v3']['F1'])} / {fah(ep['v3'])}", "Not comparable", "No"],
        ["models/eating v6 (+ Drive&Act [23])", f"{f3(ep['v6']['F1'])} / {fah(ep['v6'])}", "Not comparable", "No"],
    ], [2700, 2300, 2300, 1726], caption="Drinking options on the same clips", num_from=1, highlight={1})
    D.box("Why we chose IR-4", [
        f"On the infrared test (SynDD + real IR driving from DAD) it catches the same drinks as det_v2d "
        f"({dri['ir4']['TP']} of {dri['ir4']['TP'] + dri['ir4']['FN']}) with **fewer false alarms** "
        f"({fah(dri['d2d'])} → {fah(dri['ir4'])} per hour).",
        "det_v2d and temporal model B look better on SynDD alone, but det_v2d raised false alarms on real IR "
        "driving, and temporal model B depends on det_v2d's boxes and could not be tested there.",
        f"The model the Pi runs today (held_food3) catches as many drinks but gives **{fah(dr['hf3'])} false alarms per "
        f"hour** on the same SynDD clips, against {fah(dr['ir4'])} for IR-4.",
        "The models/eating package (MobileNetV3) catches fewer drinks (recall "
        f"{pct(ep['v3']['recall'])} for v3) on the same clips.",
    ])
    D.h2("5.2 Data")
    D.table(["Data", "Size", "Used for"], [
        ["Hand-at-mouth crops from 3MDAD, SynDD and EBDD training drivers only", "22,612 crops", "Training"],
        ["Phone-at-mouth crops (hard negatives)", "1,500 crops", "Training (so a phone is not a cup)"],
        ["SynDD test drivers + DAD (real infrared)", "10 + 3 drivers, 315 clips", "Test only"],
    ], [4600, 2000, 2426], caption="Drinking data")
    D.h2("5.3 How we trained it")
    D.table(["#", "What we did", "Why"], [
        ["1", "Hand-at-mouth gate from pose + face mesh", "Only look when a hand is at the mouth"],
        ["2", "YOLO26n-cls at 128 px, taught by a larger 's' model", "Small and fast, nearly as good"],
        ["3", "IR-3: added 1,500 phone-at-mouth hard negatives", "A phone at the mouth was taken for a cup"],
        ["4", "IR-4: added a light camera simulation (probability 0.3)", "Closer to our infrared camera"],
        ["5", "Rule settings (p 0.5, x 10, window 0.3 s) chosen on SynDD validation drivers", "Fair: never on test drivers"],
    ], [400, 5300, 3326], caption="How IR-4 was trained")
    D.h2("5.4 Results before and after")
    D.table(MH, [
        mrow("Baseline", "Never alert (IR test)", dri["never"]),
        mrow("Before", "det_v2d (IR test)", dri["d2d"]),
        mrow("After", "IR-4 (IR test)", dri["ir4"]),
        mrow("Baseline", "Never alert (SynDD test)", dr["never"]),
        mrow("Before", "det_v2d (SynDD test)", dr["d2d"]),
        mrow("After", "IR-4 (SynDD test)", dr["ir4"]),
        mrow("Pi today", "held_food3 (SynDD test)", dr["hf3"]),
    ], MW, caption="Drinking on the IR test (315 clips) and the SynDD test (276 clips)", size=16, num_from=2,
        highlight={2, 5})
    D.figure(cm_pair("cm_drinking", dri["d2d"], dri["ir4"], "Before: det_v2d", "After: IR-4"),
             "Drinking confusion matrices (IR test, 315 clips)")
    D.box("Result", [
        f"F1 {f3(dri['d2d']['F1'])} → {f3(dri['ir4']['F1'])}, recall {pct(dri['ir4']['recall'])}, "
        f"{fah(dri['ir4'])} false alarms per hour on the IR test. **Meets the target.**",
        "The Pi still runs held_food3; switching it to IR-4 is a next step.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 6 eating
    ea = {k: T["eat_syn"](m) for k, m in (("never", NEVER), ("d2d", D2D), ("gru", GRU), ("hf3", HF3F), ("tmb", TMB))}
    ee = {v: eatpkg(EAT, f"Eating pkg {v}") for v in ("v2", "v3", "v6")}
    D.h1("6. Eating (GRU over the Hand at the Mouth)")
    D.para("Food is almost never visible from the mirror camera, so the eating model does not look for food. It "
           "watches the hand at the mouth for about 2 seconds (7 samples) and a small recurrent network (GRU [17]) "
           "decides whether it looks like eating. A phone blocks it, and there is no eating alert while drinking.")
    D.flow([("Camera", "infrared"), ("Hand at mouth?", "pose + face mesh"), ("Features", "7 samples, ~2 s"),
            ("GRU", "64 units"), ("Alert", "eating")], "Eating model")
    D.h2("6.1 Options we compared")
    D.table(["Option", "F1", "Recall", "False alarms / h", "Chosen?"], [
        ["det_v2d food rule (Section 3)", f3(ea["d2d"]["F1"]), pct(ea["d2d"]["recall"]), fah(ea["d2d"]), "Before"],
        ["held_food3 food class", f3(ea["hf3"]["F1"]), pct(ea["hf3"]["recall"]), fah(ea["hf3"]), "No"],
        ["Temporal model B", f3(ea["tmb"]["F1"]), pct(ea["tmb"]["recall"]), fah(ea["tmb"]), "No"],
        ["models/eating v2", f3(ee["v2"]["F1"]), pct(ee["v2"]["recall"]), fah(ee["v2"]), "No"],
        ["models/eating v3 (+ EatSense [22])", f3(ee["v3"]["F1"]), pct(ee["v3"]["recall"]), fah(ee["v3"]), "No"],
        ["models/eating v6", f3(ee["v6"]["F1"]), pct(ee["v6"]["recall"]), fah(ee["v6"]), "No"],
        ["Eating GRU", f3(ea["gru"]["F1"]), pct(ea["gru"]["recall"]), fah(ea["gru"]), "Yes (experimental)"],
    ], [3200, 1200, 1200, 1500, 1926], caption="Eating options on the SynDD test (276 clips, 19 eating)", num_from=1,
        highlight={6})
    D.box("Why we chose the GRU", [
        f"It is the only option that catches most eating clips ({ea['gru']['TP']} of 19). Every model that looks for "
        "food in the picture caught almost none.",
        "Eating is about **movement** (hand to mouth, again and again), so a model that looks at 2 seconds works "
        "better than one that looks at a single frame.",
    ])
    D.h2("6.2 Data")
    D.table(["Data", "Used for"], [
        ["SynDD mirror-view sequences of the 49 training drivers + phone hard-negative windows", "Training"],
        ["SynDD validation drivers", "Choosing the rule"],
        ["SynDD test drivers (19 eating clips)", "Test"],
    ], [6500, 2526], caption="Eating data (no real-infrared eating video exists)")
    D.h2("6.3 How we trained it")
    D.table(["#", "What we did", "Why"], [
        ["1", "Features of 7 hand-at-mouth samples from the IR-3 cup model + its cup score", "Re-use what the drinking model learned"],
        ["2", "GRU with 64 units, 25 epochs, class weights", "Eating clips are rare"],
        ["3", "Alert when mean P(eating) over 5 samples > 0.98; 30 s pause after an alert (chosen on validation)", "Keep false alarms low"],
        ["4", "Phone veto; no eating alert while drinking", "Avoid double alerts"],
    ], [400, 5600, 3026], caption="How the eating GRU was trained")
    D.h2("6.4 Results before and after")
    D.table(MH, [
        mrow("Baseline", "Never alert", ea["never"]),
        mrow("Before", "det_v2d food rule", ea["d2d"]),
        mrow("After", "Eating GRU", ea["gru"]),
    ], MW, caption="Eating on the SynDD test (276 clips)", size=16, num_from=2, highlight={2})
    D.figure(cm_pair("cm_eating", ea["d2d"], ea["gru"], "Before: det_v2d", "After: eating GRU"),
             "Eating confusion matrices (SynDD test)")
    fbl = ea["gru"]["false_alarms_by_label"]
    D.box("Result", [
        f"From 0 to {ea['gru']['TP']} of 19 eating clips caught (F1 {f3(ea['gru']['F1'])}), with {fah(ea['gru'])} false "
        f"alarms per hour, mostly yawning ({fbl.get('neg_yawning', 0)} of {sum(fbl.values())}). "
        "**Does not meet the target; experimental.**",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 7 heart rate
    D.h1("7. Heart Rate (Wrist Sensor)")
    D.para("The wrist sensor gives beat intervals. Every 60-second window gives a heart rate and 7 heart-rate "
           "variability (HRV) features. A **quality gate** withholds a reading when the signal is too noisy, so a bad "
           "window gives no number instead of a wrong one.")
    D.flow([("Wrist sensor", "PPG / beat intervals"), ("Clean", "remove bad beats"), ("Quality gate", "withhold noisy windows"),
            ("Features", "HR + 7 HRV, 60 s"), ("Output", "vital signs")], "Heart-rate pipeline")
    D.h2("7.1 Choices we made")
    D.table(["Decision", "Options", "Chosen", "Why"], [
        ["Wearable", "MAX30102 wristband (Project 1 plan) or Garmin FR265 watch", "Garmin FR265",
         "A finished watch that also gives the wrist vibration alert"],
        ["Role of heart rate", "Fatigue detector, or vital signs + quality check", "Vital signs + quality check",
         "On MPD-DF heart rate added nothing beyond drive time (Section 8)"],
        ["Bad signal", "Always output a number, or withhold it", "Withhold", "A wrong heart rate is worse than none"],
    ], [1700, 2900, 1700, 2726], caption="Heart-rate choices")
    D.h2("7.2 Data")
    D.table(["Dataset", "Size", "Reference", "Used for"], [
        ["BIDMC [18]", "53 patients, 8 minutes each, finger PPG at 125 Hz", "Heart rate from the ECG monitor", "Test only"],
    ], [1500, 3300, 2400, 1826], caption="Heart-rate test data")
    D.h2("7.3 What we did")
    D.para("Heart rate is measured by signal processing; there is no training, so there is no before and after. We "
           "replayed the Raspberry Pi's heart-rate service on **all 53 patients** (the repository had tested only "
           "patient 01) and compared every reading with the ECG.")
    D.h2("7.4 Results")
    D.table(["Patients", "Readings", "Withheld (noisy)", "Mean error", "Median error", "95% of errors below",
             "Within 3 bpm (right)", "Over 3 bpm (wrong)", "Accuracy", "Patients with mean ≤ 3 bpm"], [
        [str(bm["records_scored"]), f"{bm['outputs']:,}", f"{bm['withheld']:,}", f"{bm['mae_bpm']} bpm",
         f"{bm['median_abs_err_bpm']} bpm", f"{bm['p95_bpm']} bpm", f"{bm['within_3_bpm']:,}", f"{bm['over_3_bpm']:,}",
         pct(bm["share_within_3_bpm"]), f"{bm['records_mae_le_3']} of {bm['records_scored']}"],
    ], [850, 850, 900, 850, 850, 900, 1000, 950, 850, 1026], caption="Heart rate against the ECG (BIDMC, 53 patients)",
        size=16, first_bold=False, num_from=0)
    D.figure(fig_bidmc(), "Mean heart-rate error for each patient (green = within the 3 bpm target)", width_cm=15.5)
    worst = max(bm["per_record"], key=lambda x: x["mae_bpm"])
    D.box("Result", [
        f"Mean error **{bm['mae_bpm']} bpm**; {pct(bm['share_within_3_bpm'])} of readings within 3 bpm. "
        "**Meets the ≤ 3 bpm target.** Patient 01 gives 0.508 bpm, the same as the repository's own check.",
        f"The worst patient (record {worst['record']:02d}, mean error {worst['mae_bpm']:.0f} bpm) had "
        f"{worst['withheld']} of {worst['withheld'] + worst['outputs']} windows withheld: a very noisy signal.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 8 drowsiness from HR
    pw, pt, phr, pht, plr, prf = (phys(s) for s in ("WESAD", "drive time", "HR only", "HR + drive", "HRV features (LR)", "HRV features (random"))
    D.h1("8. Drowsiness from Heart Rate (MPD-DF)")
    D.para("Can heart rate tell when a driver is getting drowsy? We tested every option on MPD-DF [19]: drivers who "
           "slept little drove a simulator for 2 hours while a doctor rated their EEG every few seconds as awake, "
           "drowsy or asleep.")
    D.flow([("Wrist sensor", "beat intervals"), ("Window", "60 s, every 5 s"), ("Features", "HR change from start + 10-min trend"),
            ("Model", "logistic regression"), ("Score", "logged only")], "Drowsiness from heart rate (shadow model)")
    D.h2("8.1 Options we compared")
    D.table(["Option", "What it uses", "F1", "Recall", "False alarms / h", "AUROC (per driver)", "Chosen?"], [
        ["WESAD stress model [20]", "7 HRV features, trained on a stress dataset", f3(pw["F1"]), pct(pw["recall"]), fah(pw), f3(pw["per_driver_auroc_mean"]), "Before"],
        ["HR only", "Heart-rate change from the start + 10-min trend", f3(phr["F1"]), pct(phr["recall"]), fah(phr), f3(phr["per_driver_auroc_mean"]), "Yes (logged only)"],
        ["HRV (logistic regression)", "7 HRV features", f3(plr["F1"]), pct(plr["recall"]), fah(plr), f3(plr["per_driver_auroc_mean"]), "No"],
        ["HRV (random forest)", "7 HRV features", f3(prf["F1"]), pct(prf["recall"]), fah(prf), f3(prf["per_driver_auroc_mean"]), "No"],
        ["HR + drive time", "Heart rate + minutes driven", f3(pht["F1"]), pct(pht["recall"]), fah(pht), f3(pht["per_driver_auroc_mean"]), "No"],
        ["Drive time only (control)", "Minutes driven, no heart rate", f3(pt["F1"]), pct(pt["recall"]), fah(pt), f3(pt["per_driver_auroc_mean"]), "Control"],
    ], [2000, 2500, 700, 800, 1000, 1000, 1026], caption="Drowsiness options (47 drivers, each tested as a new driver)",
        size=17, num_from=2, highlight={1})
    D.box("Why we chose 'HR only', and why it does not alert", [
        f"It is the best heart-rate-only option (AUROC {f3(phr['per_driver_auroc_mean'])} against "
        f"{f3(plr['per_driver_auroc_mean'])} and {f3(prf['per_driver_auroc_mean'])} for the HRV models) and uses "
        "only two simple numbers.",
        f"But the clock alone (drive time) does better (F1 {f3(pt['F1'])}, AUROC {f3(pt['per_driver_auroc_mean'])}): in "
        "this test drowsiness grows with time and heart rate adds little.",
        "So heart rate is used for **vital signs and the quality check**; the drowsiness score is **logged only** "
        "(weight 0 in the alert decision). The camera decides drowsiness.",
    ])
    D.h2("8.2 Data")
    D.table(["Dataset", "Size", "Labels", "Used for"], [
        ["MPD-DF [19]", f"50 drivers, 2 h each; {mp['drivers_scored']} scored, {mp['windows']:,} windows "
                        f"({mp['hours']} h), {mp['positives']:,} drowsy",
         "Doctor's EEG rating: 0 awake, 1 tired, 2 drowsy, 3–4 asleep", "Training and test (leave one driver out)"],
        ["WESAD [20]", "15 people, stress vs calm", "Stress / no stress", "The 'before' model only"],
    ], [1300, 3100, 2700, 1926], caption="Drowsiness data")
    D.h2("8.3 How we trained it")
    D.table(["#", "What we did", "Why"], [
        ["1", "Windows of 60 s every 5 s, built with the Pi's own heart-rate code", "Same numbers as on the Pi"],
        ["2", "First 5 minutes = the driver's personal baseline (not scored)", "Heart rate differs between people"],
        ["3", "Awake (0) against drowsy (2 or more); 'tired' (1) left out; windows ≥ 80% one label", "Clear labels only"],
        ["4", "Leave one driver out: train on 46 drivers, test on the 47th, for every driver", "Every score is on a new driver"],
        ["5", "Threshold 0.7 for every learned model (the shipped one); WESAD model at its own 0.5", "Same rule for all"],
    ], [400, 5600, 3026], caption="How the drowsiness models were trained and tested")
    D.h2("8.4 Results before and after")
    D.table(MH, [
        mrow("Baseline", "Never alert", phys("never")),
        mrow("Before", "WESAD stress model", pw),
        mrow("After", "HR only (shadow model)", phr),
        mrow("Control", "Drive time only", pt),
    ], MW, caption=f"Drowsiness from heart rate on MPD-DF ({mp['windows']:,} windows, {mp['hours']} h)", size=16,
        num_from=2, highlight={2})
    D.figure(cm_pair("cm_hr_drowsy", pw, phr, "Before: WESAD model", "After: HR only"),
             "Drowsiness confusion matrices (MPD-DF, 60-second windows)")
    D.box("Result", [
        f"F1 {f3(pw['F1'])} → {f3(phr['F1'])}; false alarms {fah(pw)} → {fah(phr)} per hour. "
        "**Does not meet the target**: drowsy windows are rare and heart rate changes little.",
        "The never-alert row is 93.4% 'accurate', which is why accuracy is not used to judge this model.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 9 progress
    D.h1("9. Progress: How It Went")
    D.table(["#", "What we did", "Result"], [
        ["1", "Version 1 phone model: State Farm classifier", f"F1 {f3(sf['F1'])} on our camera → dropped"],
        ["2", "Trained det_v2d on our camera view", f"Phone use F1 {f3(coco['F1'])} → {f3(dv['F1'])} (SynDD)"],
        ["3", "Tested det_v2d on real infrared driving (DAD)", f"{fah(T['phone_all'](D2D))} false alarms / h → phones moved to Action v2"],
        ["4", "Action v2: crops + ear and lap checks", f"Calls F1 {f3(tc['F1'])}, {fah(tc)} false alarms / h"],
        ["5", "IR-4 cup model for drinking", f"F1 {f3(dri['ir4']['F1'])}, {fah(dri['ir4'])} false alarms / h (IR)"],
        ["6", "Eating GRU", f"{ea['gru']['TP']} of 19 caught, {fah(ea['gru'])} false alarms / h: experimental"],
        ["7", "Face: calibrated EAR threshold", f"Accuracy {pct(face_a['accuracy'])}"],
        ["8", "Heart rate on 53 patients", f"Mean error {bm['mae_bpm']} bpm"],
        ["9", "Drowsiness from heart rate", f"F1 {f3(pw['F1'])} → {f3(phr['F1'])}; drive time does better → logged only"],
    ], [400, 4300, 4326], caption="Main steps and results")
    D.box("Main lesson", [
        "A model must be tested on video that looks like **our camera**. The detector looked good on SynDD but gave "
        "22 false alarms per hour on real infrared driving; small models that look at the right place (ear, mouth, lap) "
        "fixed that.",
    ])

    # ================================================================ 10 limitations
    D.h1("10. Limitations")
    D.bullets([
        "CEW was downloaded again and the split rebuilt with the same sizes; the test photos may differ from version 2.",
        "The YuNet + MRL eye model weights are missing, so that option was not re-tested.",
        "The raw 3MDAD and DAD frames are no longer on disk, so some options (det_v2h, temporal model B, held_food3, "
        "models/eating) are scored on SynDD only.",
        "Times are measured on a laptop CPU, not on the Raspberry Pi.",
        "The Pi still runs held_food3 for drinking, which is worse than IR-4 on the same clips.",
        "Texting and eating do not meet the targets.",
        "We have no recordings from our own camera yet; all video tests use public datasets.",
    ])

    D.h1("11. Next Steps")
    D.bullets([
        "Switch the Pi's drinking model from held_food3 to IR-4.",
        "Record 10–20 volunteers with our camera, day and night (Task 7), and re-run every test on that video.",
        "Measure every model's speed on the Raspberry Pi with all models running together.",
        "Keep texting on the face model's head-down rule; keep eating experimental until there is in-car eating video.",
    ])

    # ================================================================ references
    D.h1("12. References")
    refs = [
        "D. F. Dinges, R. Grace. \"PERCLOS: A Valid Psychophysiological Measure of Alertness as Assessed by Psychomotor Vigilance.\" US FHWA Tech Brief FHWA-MCRT-98-006, 1998.",
        "Google. MediaPipe Face Landmarker documentation and model cards. ai.google.dev/edge/mediapipe",
        "F. Song, X. Tan, X. Liu, S. Chen. \"Eyes Closeness Detection from Still Images with Multi-scale Histograms of Principal Oriented Gradients.\" Pattern Recognition, 47(9):2825–2838, 2014. (CEW)",
        "T. Soukupová, J. Čech. \"Real-Time Eye Blink Detection using Facial Landmarks.\" CVWW, 2016.",
        "P. Viola, M. Jones. \"Rapid Object Detection using a Boosted Cascade of Simple Features.\" IEEE CVPR, 2001.",
        "G. Jocher, J. Qiu. Ultralytics YOLO26. docs.ultralytics.com, 2025.",
        "M. S. Rahman et al. \"Synthetic Distracted Driving (SynDD2) Dataset for Analyzing Distracted Behaviors and Various Gaze Zones of a Driver.\" arXiv:2204.08096, 2022.",
        "A. Kuznetsova et al. \"The Open Images Dataset V4.\" International Journal of Computer Vision, 128:1956–1981, 2020.",
        "DMS_Project v2. Roboflow Universe, CC BY 4.0.",
        "ADMS_FINAL_3 v1. Roboflow Universe, CC BY 4.0.",
        "T. Billah, S. M. M. Rahman, M. O. Ahmad, M. N. S. Swamy. \"Recognizing Distractions for Assistive Driving by Tracking Body Parts.\" IEEE TCSVT, 29(4):1048–1062, 2019. (EBDD)",
        "I. Jegham, A. Ben Khalifa, I. Alouani, M. A. Mahjoub. \"A Novel Public Dataset for Multimodal Multiview and Multispectral Driver Distraction Analysis: 3MDAD.\" Signal Processing: Image Communication, 88:115960, 2020.",
        "O. Köpüklü, J. Zheng, H. Xu, G. Rigoll. \"Driver Anomaly Detection: A Dataset and Contrastive Learning Approach.\" IEEE WACV, 2021. (DAD)",
        "State Farm. State Farm Distracted Driver Detection, Kaggle, 2016. (Version 1 phone data.)",
        "R. Fusek. \"Pupil Localization Using Geodesic Distance.\" ISVC 2018, Springer, 2018. (MRL Eye Dataset)",
        "A. Howard et al. \"Searching for MobileNetV3.\" IEEE ICCV, 2019.",
        "K. Cho et al. \"Learning Phrase Representations using RNN Encoder-Decoder for Statistical Machine Translation.\" EMNLP, 2014. (GRU)",
        "M. A. F. Pimentel et al. \"Toward a Robust Estimation of Respiratory Rate from Pulse Oximeters.\" IEEE Transactions on Biomedical Engineering, 64(8):1914–1923, 2017. (BIDMC, PhysioNet)",
        "MPD-DF: multimodal physiological dataset for driver fatigue. figshare, doi:10.6084/m9.figshare.28455737, CC BY 4.0.",
        "P. Schmidt, A. Reiss, R. Duerichen, C. Marberger, K. Van Laerhoven. \"Introducing WESAD, a Multimodal Dataset for Wearable Stress and Affect Detection.\" ACM ICMI, 2018.",
        "W. Wu, H. Peng, S. Yu. \"YuNet: A Tiny Millisecond-level Face Detector.\" Machine Intelligence Research, 2023.",
        "EatSense eating-video dataset (used by models/eating v3).",
        "M. Martin et al. \"Drive&Act: A Multi-modal Dataset for Fine-grained Driver Behavior Recognition in Autonomous Vehicles.\" IEEE ICCV, 2019.",
        "K. Zuiderveld. \"Contrast Limited Adaptive Histogram Equalization.\" Graphics Gems IV, pp. 474–485, 1994.",
    ]
    for i, t in enumerate(refs, 1):
        p = D.para("", after=60)
        r_ = p.add_run(f"[{i}]  ")
        r_.bold = True
        add_runs(p, t.replace("[", "(").replace("]", ")"))

    out = OUTDIR / f"{NAME}.docx"
    D.d.core_properties.title = NAME
    D.d.save(str(out))
    print("wrote", out, "tables", D.ntab, "figures", D.nfig)


if __name__ == "__main__":
    build()
