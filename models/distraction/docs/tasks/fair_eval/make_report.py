"""Task 6 v3 report: every model, why we chose it, how we changed it, before vs after.

Same look as 'Task 6 - Dataset Preparation and Preprocessing (v2).docx' (its styles, header,
footer and Contents field are reused). One section per model (what it does, why, datasets,
fine-tuning, before vs after); each model appears once. Every number comes from results.json (written by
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
    """One section per model, always in the same order: what it does, why we chose it, datasets,
    fine-tuning, before vs after. Each model appears once; no deployment claims."""
    FIG.mkdir(parents=True, exist_ok=True)
    for old in FIG.glob("*.png"):
        old.unlink()
    D = Doc()
    tg = R["targets"]

    face_b, face_a = face("MediaPipe + EAR", "before"), face("MediaPipe + EAR", "after")
    haar_a, blink_a = face("Haar", "after"), face("MediaPipe eyeBlink", "after")
    cew = R["part1_face"]["split"]
    bm = R["part3_heart_rate_accuracy_bidmc"]
    mp = R["part3_drowsiness_mpddf"]

    det_b, det_a = T["phone_syn"](COCO), T["phone_syn"](D2D)
    sf = T["phone_syn"](SF)
    call_b, call_a = T["calls_all"](D2D), T["calls_all"](AV2)
    drk_b, drk_a = T["drink_ir"](D2D), T["drink_ir"](IR4)
    txt_b, txt_a = T["text_all"](D2D), T["text_all"](AV2)
    eat_b, eat_a = T["eat_syn"](D2D), T["eat_syn"](GRU)
    hr_b, hr_a, hr_time = phys("WESAD"), phys("HR only"), phys("drive time")

    def face_fa(row):
        return pct(row["false_alarm_rate"])

    def status(row):
        return "Meets target" if ok(row) == "Yes" else "Below target"

    def before_after(before, after, b_label, a_label, caption, fa_b=None, fa_a=None, last_header=None):
        head = MH if last_header is None else MH[:-1] + [last_header]
        D.table(head, [mrow("Before", b_label, before, fa_b), mrow("After", a_label, after, fa_a)], MW,
                caption=caption, size=16, num_from=2, highlight={1})

    # ================================================================ cover
    D.cover("TASK 6", "Model Choice, Training and Evaluation",
            "Every model of the driver monitoring system: why we chose it, the datasets, the fine-tuning, "
            "and its scores before and after, version 3")
    D.kv([("Project", "Real-Time Driver Monitoring System (RTDMS)"),
          ("Scope", "Phone detector, phone-call model, drinking model, face model, heart rate, drowsiness from "
                    "heart rate; texting and eating (under development)"),
          ("Prepared by", "Youssef Medhat"),
          ("Date", "December 2026 (version 3)"),
          ("Programme", "B.Sc. Graduation Project, Computer Engineering, AASTMT")])
    D.page_break()
    D.contents()

    # ================================================================ 1 introduction
    D.h1("1. Introduction")
    D.para("This report covers every model of our driver monitoring system. Each model has its own section, and "
           "every section has the same five parts:")
    D.bullets(["**What it does**", "**Why we chose it**", "**Datasets**", "**Fine-tuning** (how we trained or changed it)",
               "**Results before and after**, with the same metrics and a confusion matrix"])
    D.h2("1.1 Summary at a glance")
    D.table(["Section", "Model", "Detects", "Test", "F1 before", "F1 after", "Status"], [
        ["2", "Phone detector (YOLO26n)", "Phone, drink, food", "SynDD, 276 clips", f3(det_b["F1"]), f3(det_a["F1"]), status(det_a)],
        ["3", "Phone-call model (Action v2)", "Phone calls", "540 clips", f3(call_b["F1"]), f3(call_a["F1"]), status(call_a)],
        ["4", "Drinking model (IR-4)", "Drinking", "Infrared, 315 clips", f3(drk_b["F1"]), f3(drk_a["F1"]), status(drk_a)],
        ["5", "Face model (MediaPipe + EAR)", "Eyes closed", "CEW, 1,696 photos", f3(face_b["F1"]), f3(face_a["F1"]),
         "Meets target"],
        ["6", "Heart rate", "Beats per minute", "BIDMC, 53 patients", "-", f"error {bm['mae_bpm']} bpm", "Meets target"],
        ["7", "Drowsiness from heart rate", "Drowsy driver", "MPD-DF, 47 drivers", f3(hr_b["F1"]), f3(hr_a["F1"]),
         "Below target"],
        ["8", "Texting (Action v2 + lap check)", "Texting", "540 clips", f3(txt_b["F1"]), f3(txt_a["F1"]),
         "Under development"],
        ["8", "Eating (GRU)", "Eating", "SynDD, 276 clips", f3(eat_b["F1"]), f3(eat_a["F1"]), "Under development"],
    ], [850, 2250, 1400, 1450, 800, 900, 1376], caption="Every model, F1 before and after", num_from=4, first_bold=False)
    D.h2("1.2 How every model is tested")
    D.box("Fair-testing rules (the same for every model)", [
        "Before and after are scored on the **same test set**, which the model never saw in training.",
        "Thresholds are chosen on **validation data only**; the test is scored once.",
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
        ["Confusion matrix", "TP, FN, FP and TN drawn as a 2 × 2 grid (green = right, orange = wrong)"],
    ], [2300, 6726], caption="The metrics used in every section")
    D.para("A test unit is one clip (one action, a few seconds long) for video, one photo for the face model and one "
           "60-second window for heart rate.")
    D.page_break()

    # ================================================================ 2 phone detector
    D.h1("2. Phone Detector (YOLO26n)")
    D.h2("2.1 What it does")
    D.para("A small object detector (YOLO26 nano, 2.5 million weights) [6] draws boxes around a **phone**, a **drink** "
           "or **food** in the grey (infrared) picture of the driver. A short rule turns the boxes into an alert: a "
           "phone box in at least 60% of the last second.")
    D.flow([("Camera", "infrared"), ("Driver area", "cut out the driver"), ("YOLO26n", "512 × 512, grey"),
            ("Rule", "phone ≥ 60% of 1 s"), ("Alert", "phone use")], "Phone detector")
    D.h2("2.2 Why we chose it")
    D.box("Why an object detector", [
        f"Our first phone model was a ready image classifier trained on State Farm [14] (colour photos from the "
        f"passenger side). On our infrared mirror view it gave the same phone score on every frame and never alerted "
        f"(F1 {f3(sf['F1'])}).",
        "A detector also tells **where** the object is (phone at the ear, cup at the mouth), which the other models "
        "in this report build on.",
        "YOLO26 nano is small and fast enough for an edge device.",
    ])
    D.h2("2.3 Datasets")
    D.table(["Dataset", "What it is", "How we used it"], [
        ["SynDD [7]", "Acted driving video, infrared, camera at the mirror; 69 drivers", "Training + test (49 / 10 / 10 drivers)"],
        ["Open Images V7 [8]", "Everyday photos with boxes", "Training"],
        ["DMS_Project [9]", "Driver-camera images (Roboflow)", "Training"],
        ["ADMS_FINAL_3 [10]", "In-car images (Roboflow)", "Training"],
        ["EBDD [11]", "Driver video, colour", "Training (split by driver)"],
    ], [2200, 4100, 2726], caption="Phone detector datasets")
    D.para("In total **53,889** training, **6,557** validation and **4,780** test images, including 7,010 grey copies "
           "and 7,913 copies with a real hand pasted over the phone.")
    D.h2("2.4 Fine-tuning")
    D.table(["#", "What we did", "Why"], [
        ["1", "Started from YOLO26n trained on COCO", "It already knows phones, cups and bottles"],
        ["2", "7 epochs on Open Images + SynDD + EBDD at 416 px", "Learn the in-car view"],
        ["3", "35 epochs on all five sources at 416 px", "More variety"],
        ["4", "15 epochs, grey images only, 512 px, learning rate 0.002", "Match our infrared camera"],
        ["5", "Augmentation: mosaic, flip, zoom ±50%, shift ±10%, rotate ±5°, brightness ±40%", "Robust to position and light"],
        ["6", "Thresholds phone 0.40, drink 0.45, food 0.40 chosen on the 10 validation drivers", "Never tuned on test drivers"],
    ], [400, 5300, 3326], caption="Fine-tuning steps")
    D.h2("2.5 Results before and after")
    before_after(det_b, det_a, "YOLO26n (COCO), before fine-tuning", "YOLO26n, after fine-tuning",
                 "Phone use on the SynDD test (276 clips, 10 drivers never seen in training)")
    D.figure(cm_pair("cm_phone_detector", det_b, det_a, "Before fine-tuning", "After fine-tuning"),
             "Phone detector confusion matrices")
    D.box("Result", [
        f"F1 {f3(det_b['F1'])} → {f3(det_a['F1'])}, precision {pct(det_a['precision'])}, {fah(det_a)} false alarms "
        f"per hour. Recall is {pct(det_a['recall'])}, below the target: the detector misses a phone hidden by the hand.",
        "Phone calls are therefore detected by the dedicated phone-call model in Section 3.",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 3 phone-call model
    D.h1("3. Phone-Call Model (Action v2)")
    D.h2("3.1 What it does")
    D.para("The face mesh places small crops around the driver. An **action classifier** looks at the upper body "
           "(224 px, 7 actions) and an **ear check** looks for a phone at either ear (128 px). A call alert needs "
           "'call' in at least 70% of 2 seconds with a phone at the ear.")
    D.flow([("Camera", "infrared"), ("Face mesh", "places the crops"), ("Classifiers", "action + ear check"),
            ("Rule", "70% of 2 s"), ("Alert", "phone call")], "Phone-call model")
    D.h2("3.2 Why we chose it")
    D.box("Why a crop classifier", [
        "The crops show the hand and phone **large**, so a small model sees them better than a detector looking at the "
        "whole cabin.",
        "The **ear check** confirms there is a real phone, so talking, singing or a hand on the face do not raise a "
        "call alert.",
        f"On real infrared driving the detector of Section 2 took the steering wheel for a phone "
        f"({fah(call_b)} false alarms per hour on these clips); this model fixes that.",
    ])
    D.h2("3.3 Datasets")
    D.table(["Dataset", "What we used", "Split"], [
        ["SynDD mirror view [7]", "52,125 frames", "49 / 10 / 10 drivers"],
        ["SynDD fisheye", "6,188 frames", "Training"],
        ["3MDAD front, grey [12]", "60,655 frames", "35 training / 15 test drivers"],
        ["EBDD, grey [11]", "5,972 frames", "Training"],
        ["Ear check crops", "9,626 phone crops (Open Images, DMS_Project, ADMS_FINAL_3, detector boxes) + empty-hand crops", "Training"],
        ["DAD [13]", "Real infrared driving, 3 drivers", "Test only"],
    ], [2400, 4400, 2226], caption="Phone-call model datasets (62,085 balanced training crops)")
    D.h2("3.4 Fine-tuning")
    D.table(["#", "What we did", "Why"], [
        ["1", "YOLO26n-cls classifier from ImageNet weights, 224 px crop, 7 actions", "Small and fast"],
        ["2", "Kept the best epoch (epoch 5, validation top-1 0.655)", "Later epochs over-fitted"],
        ["3", "Ear check: 128 px crops at both ears, trained on phone and empty-hand crops", "Confirms a real phone"],
        ["4", "Thresholds (ear 0.5, 70% of 2 s) chosen on the SynDD validation drivers", "Never tuned on test drivers"],
        ["5", "Exported to INT8", "Smaller and faster"],
    ], [400, 5600, 3026], caption="Fine-tuning steps")
    D.h2("3.5 Results before and after")
    before_after(call_b, call_a, "Phone detector (Section 2)", "Phone-call model (Action v2)",
                 "Phone calls on 540 clips (SynDD + 3MDAD + DAD test drivers)")
    D.figure(cm_pair("cm_phone_call", call_b, call_a, "Before: phone detector", "After: phone-call model"),
             "Phone-call confusion matrices")
    D.box("Result", [
        f"F1 {f3(call_b['F1'])} → {f3(call_a['F1'])}, recall {pct(call_a['recall'])}, false alarms "
        f"{fah(call_b)} → {fah(call_a)} per hour. **Meets the target.**",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 4 drinking
    D.h1("4. Drinking Model (IR-4)")
    D.h2("4.1 What it does")
    D.para("A pose and face-mesh check finds the hand at the mouth. A 128 px grey crop there goes to a small "
           "classifier: **cup** or **empty hand**. A short-window rule raises the drinking alert; a phone at the ear "
           "blocks it.")
    D.flow([("Camera", "infrared"), ("Hand at mouth?", "pose + face mesh"), ("Cup classifier", "128 px crop"),
            ("Rule", "short window + phone check"), ("Alert", "drinking")], "Drinking model")
    D.h2("4.2 Why we chose it")
    D.box("Why a cup classifier at the mouth", [
        "Drinking means a cup **at the mouth**, so the model only looks there. This ignores cups in a holder or on "
        "the seat.",
        f"On real infrared driving the detector of Section 2 raised {fah(drk_b)} false alarms per hour; this model "
        f"catches the same drinks with {fah(drk_a)}.",
    ])
    D.h2("4.3 Datasets")
    D.table(["Data", "Size", "Used for"], [
        ["Hand-at-mouth crops from 3MDAD, SynDD and EBDD training drivers", "22,612 crops", "Training"],
        ["Phone-at-mouth crops (hard negatives)", "1,500 crops", "Training (so a phone is not taken for a cup)"],
        ["SynDD test drivers + DAD (real infrared)", "10 + 3 drivers, 315 clips", "Test only"],
    ], [4600, 2000, 2426], caption="Drinking model datasets")
    D.h2("4.4 Fine-tuning")
    D.table(["#", "What we did", "Why"], [
        ["1", "Hand-at-mouth gate from pose + face mesh", "Only look when a hand is at the mouth"],
        ["2", "YOLO26n-cls at 128 px, taught by a larger model", "Small and fast, nearly as good"],
        ["3", "Added 1,500 phone-at-mouth hard negatives", "A phone at the mouth was taken for a cup"],
        ["4", "Added a light camera simulation (probability 0.3)", "Closer to our infrared camera"],
        ["5", "Rule settings (window 0.3 s) chosen on the SynDD validation drivers", "Never tuned on test drivers"],
    ], [400, 5300, 3326], caption="Fine-tuning steps")
    D.h2("4.5 Results before and after")
    before_after(drk_b, drk_a, "Phone detector drink rule (Section 2)", "Drinking model (IR-4)",
                 "Drinking on the infrared test (315 clips: SynDD + DAD)")
    D.figure(cm_pair("cm_drinking", drk_b, drk_a, "Before: detector drink rule", "After: drinking model"),
             "Drinking confusion matrices")
    D.box("Result", [
        f"F1 {f3(drk_b['F1'])} → {f3(drk_a['F1'])}, recall {pct(drk_a['recall'])}, false alarms "
        f"{fah(drk_b)} → {fah(drk_a)} per hour. **Meets the target.**",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 5 face
    D.h1("5. Face Model (MediaPipe + EAR)")
    D.h2("5.1 What it does")
    D.para("The face model finds 478 points on the face [2]. From six points around each eye it measures the eye "
           "aspect ratio, **EAR** [4]: eye height divided by eye width. Below a threshold the eye counts as closed; "
           "blinks, PERCLOS [1] and long closures follow from that. The same points give head pose and gaze.")
    D.flow([("Camera", "infrared"), ("MediaPipe", "478 face points"), ("EAR", "eye height ÷ width"),
            ("Threshold", "calibrated"), ("Eyes closed", "blinks, PERCLOS")], "Face model")
    D.h2("5.2 Why we chose it")
    D.box("Why MediaPipe + EAR", [
        "**One model, three jobs**: the same 478 points give eyes, head pose and gaze.",
        f"**Accurate**: F1 {f3(face_a['F1'])} on CEW. We also tried OpenCV's Haar eye detector [5]: F1 "
        f"{f3(haar_a['F1'])} even after tuning.",
        "**Can be calibrated for each driver**: EAR is a simple measurement, so each driver's threshold can be set "
        "from 2 s with eyes open and 2 s closed.",
        "**No training data needed**: Google's model is used as shipped; we only choose the threshold.",
    ])
    D.h2("5.3 Datasets")
    D.table(["Dataset", "Size", "Split", "Used for"], [
        ["CEW [3]", "2,423 face photos (1,192 closed, 1,231 open), colour, 100 × 100",
         f"Tuning {cew['tuning']:,} (30%) / test {cew['test']:,} (70%)", "Tuning: the threshold. Test: the final score"],
    ], [1300, 2900, 2500, 2326], caption="Face model dataset")
    D.h2("5.4 Fine-tuning")
    D.para("The face network is Google's, so it is not retrained. What we tune is the eye-closed threshold:")
    D.table(["#", "What we did", "Why"], [
        ["1", "Padded each photo by 50 px and resized it to 400 × 400", "The face finder needs a margin around the face"],
        ["2", "Before: the default threshold (closed when EAR < 0.14)", "Starting point"],
        ["3", f"After: threshold chosen on the {cew['tuning']} tuning photos (best F1) → EAR < {face_a['threshold']}",
         "Tuning photos are never in the test"],
        ["4", "Live video: 3-frame median filter on EAR, CLAHE contrast at night [19]", "Removes one-frame noise"],
    ], [400, 5000, 3626], caption="Fine-tuning steps")
    D.h2("5.5 Results before and after")
    before_after(face_b, face_a, f"Default threshold (EAR < {face_b['threshold']})",
                 f"Calibrated threshold (EAR < {face_a['threshold']})",
                 "Eyes closed on the CEW test (1,696 photos, 834 closed)", face_fa(face_b), face_fa(face_a),
                 "False alarms (% of open eyes)")
    D.figure(cm_pair("cm_face", face_b, face_a, "Before calibration", "After calibration"),
             "Face model confusion matrices")
    D.box("Result", [
        f"Accuracy {pct(face_b['accuracy'])} → {pct(face_a['accuracy'])}, recall {pct(face_b['recall'])} → "
        f"{pct(face_a['recall'])}, F1 {f3(face_b['F1'])} → {f3(face_a['F1'])}. **Meets the ≥ 85% accuracy target.**",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 6 heart rate
    D.h1("6. Heart Rate")
    D.h2("6.1 What it does")
    D.para("The wrist sensor gives beat intervals. Every 60-second window gives a heart rate and 7 heart-rate "
           "variability (HRV) features. A **quality gate** withholds a reading when the signal is too noisy, so a bad "
           "window gives no number instead of a wrong one.")
    D.flow([("Wrist sensor", "beat intervals"), ("Clean", "remove bad beats"), ("Quality gate", "withhold noisy windows"),
            ("Features", "HR + 7 HRV, 60 s"), ("Output", "heart rate")], "Heart-rate pipeline")
    D.h2("6.2 Why we chose it")
    D.box("Why signal processing with a quality gate", [
        "Heart rate is computed directly from the beats, so it needs no training data.",
        "A wrong heart rate is worse than none, so noisy windows are withheld.",
    ])
    D.h2("6.3 Datasets")
    D.table(["Dataset", "Size", "Reference", "Used for"], [
        ["BIDMC [16]", "53 patients, 8 minutes each, finger PPG at 125 Hz", "Heart rate from the ECG monitor", "Test only"],
    ], [1500, 3300, 2400, 1826], caption="Heart-rate dataset")
    D.h2("6.4 Fine-tuning")
    D.para("None: there is no training, so there is no before and after. We ran our heart-rate code on all 53 "
           "patients and compared every reading with the ECG.")
    D.h2("6.5 Results")
    D.table(["Patients", "Readings", "Withheld (noisy)", "Mean error", "Median error", "95% of errors below",
             "Within 3 bpm", "Over 3 bpm", "Accuracy (within 3 bpm)", "Patients with mean ≤ 3 bpm"], [
        [str(bm["records_scored"]), f"{bm['outputs']:,}", f"{bm['withheld']:,}", f"{bm['mae_bpm']} bpm",
         f"{bm['median_abs_err_bpm']} bpm", f"{bm['p95_bpm']} bpm", f"{bm['within_3_bpm']:,}", f"{bm['over_3_bpm']:,}",
         pct(bm["share_within_3_bpm"]), f"{bm['records_mae_le_3']} of {bm['records_scored']}"],
    ], [850, 850, 900, 850, 850, 900, 1000, 950, 850, 1026], caption="Heart rate against the ECG (BIDMC, 53 patients)",
        size=16, first_bold=False, num_from=0)
    D.figure(fig_bidmc(), "Mean heart-rate error for each patient (green = within the 3 bpm target)", width_cm=15.5)
    D.box("Result", [
        f"Mean error **{bm['mae_bpm']} bpm**; {pct(bm['share_within_3_bpm'])} of readings within 3 bpm. "
        "**Meets the ≤ 3 bpm target.**",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 7 drowsiness from HR
    D.h1("7. Drowsiness from Heart Rate")
    D.h2("7.1 What it does")
    D.para("A logistic-regression model gives a drowsiness score from two numbers: how much the heart rate has "
           "changed since the start of the drive, and its trend over the last 10 minutes.")
    D.flow([("Wrist sensor", "beat intervals"), ("Window", "60 s, every 5 s"), ("Features", "HR change + 10-min trend"),
            ("Model", "logistic regression"), ("Score", "drowsiness")], "Drowsiness from heart rate")
    D.h2("7.2 Why we chose it")
    D.box("Why heart-rate change and trend", [
        "Sleepy drivers' heart rate drops, and the drop differs between people, so the model compares each driver "
        "with their own start.",
        "Our first model was trained on WESAD [18], a stress dataset; it did not transfer to drowsy driving, so we "
        "trained on real drowsy drivers.",
    ])
    D.h2("7.3 Datasets")
    D.table(["Dataset", "Size", "Labels", "Used for"], [
        ["WESAD [18]", "15 people, stress vs calm", "Stress / no stress", "The model before"],
        ["MPD-DF [17]", f"50 sleep-deprived drivers, 2 h each in a simulator; {mp['drivers_scored']} scored, "
                        f"{mp['windows']:,} windows ({mp['hours']} h)",
         "Doctor's EEG rating: awake, tired, drowsy, asleep", "The model after: training and test"],
    ], [1300, 3300, 2500, 1926], caption="Drowsiness datasets")
    D.h2("7.4 Fine-tuning")
    D.table(["#", "What we did", "Why"], [
        ["1", "Windows of 60 s every 5 s", "Enough beats for a stable heart rate"],
        ["2", "First 5 minutes = the driver's personal baseline", "Heart rate differs between people"],
        ["3", "Awake against drowsy; 'tired' left out", "Clear labels only"],
        ["4", "Leave one driver out: train on 46 drivers, test on the 47th, for every driver", "Every score is on a new driver"],
        ["5", "Alert threshold 0.7", "Keeps false alarms low"],
    ], [400, 5600, 3026], caption="Fine-tuning steps")
    D.h2("7.5 Results before and after")
    before_after(hr_b, hr_a, "WESAD stress model", "MPD-DF heart-rate model",
                 f"Drowsiness on MPD-DF ({mp['windows']:,} windows, every driver tested as a new driver)")
    D.figure(cm_pair("cm_drowsy_hr", hr_b, hr_a, "Before: WESAD model", "After: MPD-DF model"),
             "Drowsiness confusion matrices")
    D.box("Result", [
        f"F1 {f3(hr_b['F1'])} → {f3(hr_a['F1'])}, false alarms {fah(hr_b)} → {fah(hr_a)} per hour. "
        "**Below the target**: drowsy windows are rare and heart rate changes little.",
        f"For comparison, the drive time alone gives F1 {f3(hr_time['F1'])}. So heart rate is used for vital signs; "
        "drowsiness comes from the camera (Section 5).",
    ], color=TEAL, fill="DCEFF1")
    D.page_break()

    # ================================================================ 8 under development
    D.h1("8. Under Development: Texting and Eating")
    D.box("Status", [
        "Texting and eating are **still under development**: their scores are below the targets, so they are not "
        "part of the system's alerts yet.",
    ])
    D.h2("8.1 Texting")
    D.para("The phone-call model of Section 3 has a second check, the **lap check**: a 128 px crop under the chin "
           "that looks for a phone in the hands. A texting alert needs 'texting' in 70% of 1.5 s with a phone in the "
           "lap. Datasets: the same as Section 3. Fine-tuning: the lap check was trained from the ear check on lap "
           "crops (validation AUC 0.49 → 0.84); its threshold (0.4) was chosen on the validation drivers.")
    before_after(txt_b, txt_a, "Phone detector (Section 2)", "Action v2 + lap check",
                 "Texting on 540 clips (SynDD + 3MDAD + DAD test drivers)")
    D.figure(cm_pair("cm_texting", txt_b, txt_a, "Before: phone detector", "After: lap check"),
             "Texting confusion matrices")
    D.para(f"F1 {f3(txt_b['F1'])} → {f3(txt_a['F1'])}, recall {pct(txt_a['recall'])}: the phone is often below the "
           "camera, hidden by the hands or the steering wheel.")
    D.h2("8.2 Eating")
    D.para("Food is almost never visible from the mirror camera, so the eating model watches the hand at the mouth "
           "for about 2 seconds (7 samples) and a small recurrent network (GRU [15], 64 units) decides whether it "
           "looks like eating. Datasets: SynDD sequences of the 49 training drivers, plus phone-at-mouth windows as "
           "negatives; 19 eating clips in the test. Fine-tuning: 25 epochs with class weights; alert when the mean "
           "eating score over 5 samples is above 0.98 (chosen on the validation drivers).")
    before_after(eat_b, eat_a, "Phone detector food rule (Section 2)", "Eating GRU",
                 "Eating on the SynDD test (276 clips, 19 eating)")
    D.figure(cm_pair("cm_eating", eat_b, eat_a, "Before: detector food rule", "After: eating GRU"),
             "Eating confusion matrices")
    fbl = eat_a["false_alarms_by_label"]
    D.para(f"F1 {f3(eat_b['F1'])} → {f3(eat_a['F1'])}: {eat_a['TP']} of 19 eating clips caught, but "
           f"{fah(eat_a)} false alarms per hour, mostly yawning ({fbl.get('neg_yawning', 0)} of {sum(fbl.values())}).")

    # ================================================================ 9 limitations
    D.h1("9. Limitations and Next Steps")
    D.para("**Limitations**")
    D.bullets([
        "All video tests use public datasets (SynDD, 3MDAD, DAD); we have no recordings from our own camera yet.",
        "CEW was downloaded again and its split rebuilt with the same sizes as version 2.",
        "Texting and eating are below the targets (Section 8).",
        "Heart rate is tested on hospital patients (BIDMC), not on drivers.",
    ])
    D.para("**Next steps**")
    D.bullets([
        "Record 10–20 volunteers with our camera, day and night (Task 7), and re-test every model on that video.",
        "Keep developing texting and eating with more in-car data.",
        "Measure every model's speed with all models running together.",
    ])

    # ================================================================ references
    D.h1("10. References")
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
        "State Farm. State Farm Distracted Driver Detection, Kaggle, 2016.",
        "K. Cho et al. \"Learning Phrase Representations using RNN Encoder-Decoder for Statistical Machine Translation.\" EMNLP, 2014. (GRU)",
        "M. A. F. Pimentel et al. \"Toward a Robust Estimation of Respiratory Rate from Pulse Oximeters.\" IEEE Transactions on Biomedical Engineering, 64(8):1914–1923, 2017. (BIDMC, PhysioNet)",
        "MPD-DF: multimodal physiological dataset for driver fatigue. figshare, doi:10.6084/m9.figshare.28455737, CC BY 4.0.",
        "P. Schmidt, A. Reiss, R. Duerichen, C. Marberger, K. Van Laerhoven. \"Introducing WESAD, a Multimodal Dataset for Wearable Stress and Affect Detection.\" ACM ICMI, 2018.",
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
