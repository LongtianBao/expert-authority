"""Build the 7-slide Expert Authority deck (native shapes and charts) with python-pptx.

Usage: python build_deck.py NOTES_SOURCE.pptx OUT.pptx
Speaker notes are copied slide by slide from NOTES_SOURCE.pptx (normally the current
presentation/Expert-Authority.pptx); the same narration is kept in presentation/README.md.
Requires python-pptx. Slides use the Palatino Linotype font that ships with Microsoft Office.
"""
import sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.ns import qn
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_MARK, XL_TICK_LABEL_POSITION
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls

FONT = "Palatino Linotype"
INK, GRAY, LGRAY = "1F2328", "6B7280", "9AA1AB"
GREEN, GREEN_T, GREEN_BG = "3B8A68", "DCE9E1", "EFF5F1"
PERI, PERI_T, PERI_D, PERI_L = "A9B7DB", "DDE4F2", "6C84B8", "D3DAEE"
AMBER, AMBER_T, AMBER_D = "E9B949", "FBEBD0", "B8860B"
NAVY, GRID, CARD = "2B3140", "E3E5E8", "F3F4F6"
RED, RED_T = "B8493F", "F6E1DD"
WHITE = "FFFFFF"
SIZE_RAMP = [PERI_L, PERI, PERI_D]
L, CW = 0.6, 12.13  # left margin, content width


def rgb(h):
    return RGBColor.from_string(h)


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, italic=False, align="l",
         anchor="t", spacing=None, after=4, shape=None):
    """paras: str | list of paragraphs; paragraph: str | list of runs; run: str | (str, opts)."""
    if shape is None:
        shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = shape.text_frame
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.word_wrap = True
    m = 0
    tf.margin_left = tf.margin_right = Inches(m)
    tf.margin_top = tf.margin_bottom = Inches(0.03 if m else 0)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    if isinstance(paras, str):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
        if spacing:
            p.line_spacing = spacing
        p.space_after = Pt(after if i < len(paras) - 1 else 0)
        runs = [para] if isinstance(para, (str, tuple)) else para
        for run in runs:
            t, o = (run, {}) if isinstance(run, str) else run
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = FONT
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", italic)
            f.underline = o.get("underline", False)
            f.color.rgb = rgb(o.get("color", color))
    return shape


def box(slide, x, y, w, h, fill=CARD, line=None, radius=0.06, paras=None, kind=None, lw=1.0, **kw):
    kind = kind or (MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE)
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line)
        s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    st = s._element.find(qn("p:style"))
    if st is not None:
        s._element.remove(st)
    if paras is not None:
        kw.setdefault("anchor", "m")
        kw.setdefault("align", "c")
        text(slide, 0, 0, 0, 0, paras, shape=s, **kw)
        tf = s.text_frame
        tf.margin_left = tf.margin_right = Inches(0.1)
        tf.margin_top = tf.margin_bottom = Inches(0.04)
    return s


def rect(slide, x, y, w, h, fill):
    return box(slide, x, y, w, h, fill=fill, radius=0)


def dot(slide, cx, cy, d, fill, line=None, lw=1.25):
    return box(slide, cx - d / 2, cy - d / 2, d, d, fill=fill, line=line, kind=MSO_SHAPE.OVAL, radius=0, lw=lw)


def arrow(slide, x1, y1, x2, y2, color=INK, width=1.5, head=True):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    if head:
        ln = c.line._get_or_add_ln()
        ln.append(parse_xml('<a:tailEnd %s type="triangle" w="med" len="med"/>' % nsdecls("a")))
    return c


def callout(slide, y, h, paras, x=L, w=CW, size=16, bar=GREEN, bg=GREEN_BG):
    rect(slide, x, y, w, h, bg)
    rect(slide, x, y, 0.06, h, bar)
    text(slide, x + 0.28, y, w - 0.45, h, paras, size=size, anchor="m")


def tile(slide, x, y, w, h, big, label, fill=CARD, big_size=30, label_size=13, big_color=INK):
    box(slide, x, y, w, h, fill=fill)
    text(slide, x + 0.08, y + 0.02, w - 0.16, h - 0.04,
         [[(big, {"size": big_size, "bold": True, "color": big_color})], [(label, {"size": label_size, "color": "3F4650"})]],
         align="c", anchor="m", after=1)


def pill(slide, x, y, w, label, fill, color=INK, h=0.3, size=11.5):
    box(slide, x, y, w, h, fill=fill, radius=0.15, paras=[[(label, {"bold": True})]], size=size, color=color)


def num(slide, cx, cy, n, fill=GREEN, color=WHITE, d=0.4):
    s = dot(slide, cx, cy, d, fill)
    text(slide, 0, 0, 0, 0, [[(str(n), {"bold": True})]], shape=s, size=14, color=color, align="c", anchor="m")
    s.text_frame.margin_left = s.text_frame.margin_right = 0


def bar_chart(slide, x, y, w, h, cats, series, colors=None, point_colors=None, vmax=None, fmt='0.0"%"',
              axis_fmt='0"%"', horizontal=False, legend=False, gap=70, overlap=-8, size=13, major=None,
              label_size=None):
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals in series:
        cd.add_series(name, vals)
    kind = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.font.name = FONT
    ch.font.size = Pt(size)
    ch.font.color.rgb = rgb(INK)
    ch.has_title = False
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = True
        ch.legend.font.size = Pt(size)
        ch.legend.font.name = FONT
    va, ca = ch.value_axis, ch.category_axis
    va.minimum_scale = 0
    if vmax:
        va.maximum_scale = vmax
    if major:
        va.major_unit = major
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = rgb(GRID)
    va.major_gridlines.format.line.width = Pt(0.75)
    va.format.line.fill.background()
    va.major_tick_mark = XL_TICK_MARK.NONE
    va.tick_labels.font.size = Pt(size - 2)
    va.tick_labels.font.color.rgb = rgb(GRAY)
    va.tick_labels.font.name = FONT
    va.tick_labels.number_format = axis_fmt
    va.tick_labels.number_format_is_linked = False
    ca.format.line.color.rgb = rgb("C9CDD3")
    ca.major_tick_mark = XL_TICK_MARK.NONE
    ca.tick_labels.font.size = Pt(size)
    ca.tick_labels.font.name = FONT
    ca.has_major_gridlines = False
    if horizontal:
        ca.reverse_order = True
        va.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
    plot = ch.plots[0]
    plot.gap_width = gap
    plot.overlap = overlap
    plot.vary_by_categories = False
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.show_value = True
    dl.number_format = fmt
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(label_size or size)
    dl.font.bold = True
    dl.font.name = FONT
    dl.font.color.rgb = rgb(INK)
    for i, s in enumerate(plot.series):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = rgb((colors or [PERI])[i % len(colors or [PERI])])
        s.format.line.fill.background()
        s.invert_if_negative = False
        if point_colors:
            for j, c in enumerate(point_colors):
                pt = s.points[j]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = rgb(c)
                pt.format.line.fill.background()
    return ch


def forest(slide, x, y, w, rows, vmin, vmax, ticks, label_w=3.0, row_h=0.62, unit=" pp", size=14,
           value_w=2.3, axis_label=None):
    """Interval plot from shapes. rows: (label, sublabel, est, lo, hi, color)."""
    px, pw = x + label_w, w - label_w - value_w
    ph = row_h * len(rows)
    X = lambda v: px + (v - vmin) / (vmax - vmin) * pw
    for t in ticks:
        rect(slide, X(t) - 0.005, y, 0.01 if t else 0.02, ph, "8A9099" if t == 0 else GRID)
        text(slide, X(t) - 0.5, y + ph + 0.04, 1.0, 0.25, ("+" if t > 0 else "−" if t < 0 else "") + str(abs(t)),
             size=11, color=GRAY, align="c")
    if axis_label:
        text(slide, px, y + ph + 0.3, pw, 0.26, axis_label, size=11, color=GRAY, align="c")
    for i, (label, sub, est, lo, hi, color) in enumerate(rows):
        cy = y + row_h * (i + 0.5)
        paras = [[(label, {"bold": True})]] + ([[(sub, {"size": size - 2.5, "color": GRAY})]] if sub else [])
        text(slide, x, cy - row_h / 2, label_w - 0.15, row_h, paras, size=size, anchor="m", after=0)
        rect(slide, X(lo), cy - 0.02, X(hi) - X(lo), 0.04, color)
        for v in (lo, hi):
            rect(slide, X(v) - 0.012, cy - 0.08, 0.024, 0.16, color)
        dot(slide, X(est), cy, 0.2, color, line=WHITE)
        f = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + ("%.2f" % abs(v)).rstrip("0").rstrip(".")
        text(slide, px + pw + 0.12, cy - row_h / 2, value_w - 0.12, row_h,
             [[(f(est) + unit, {"bold": True}), ("  [%s, %s]" % (f(lo), f(hi)), {"color": GRAY, "size": size - 1})]],
             size=size, anchor="m")
    return y + ph


def dumbbell(slide, x, y, w, rows, vmax, ticks, label_w=3.2, row_h=0.8, ca=PERI, cb=GREEN, size=15):
    """rows: (label, sublabel, a, b, text_a, text_b)."""
    px, pw = x + label_w, w - label_w
    ph = row_h * len(rows)
    X = lambda v: px + v / vmax * pw
    for t in ticks:
        rect(slide, X(t) - 0.005, y, 0.01, ph, GRID)
        text(slide, X(t) - 0.5, y + ph + 0.04, 1.0, 0.25, str(t), size=11, color=GRAY, align="c")
    for i, (label, sub, a, b, ta, tb) in enumerate(rows):
        cy = y + row_h * (i + 0.5)
        if i:
            rect(slide, x, y + row_h * i, w, 0.01, GRID)
        text(slide, x, cy - row_h / 2, label_w - 0.2, row_h,
             [[(label, {"bold": True})]] + ([[(sub, {"size": size - 3, "color": GRAY})]] if sub else []),
             size=size, anchor="m", after=0)
        lo, hi = min(a, b), max(a, b)
        rect(slide, X(lo), cy - 0.02, X(hi) - X(lo), 0.04, cb)
        dot(slide, X(a), cy, 0.2, ca, line=WHITE)
        dot(slide, X(b), cy, 0.24, cb, line=WHITE)
        for v, t, bold, other in ((a, ta, False, b), (b, tb, True, a)):
            left = v < other
            text(slide, X(v) - 1.36 if left else X(v) + 0.16, cy - 0.17, 1.2, 0.34,
                 [[(t, {"bold": bold, "color": INK if bold else GRAY})]], size=size, align="r" if left else "l", anchor="m")


# ---------------------------------------------------------------- deck scaffolding
MAIN_NAV = ["Question", "Authority damage", "Reviewer size", "Limits", "Bottom line"]
TOTAL = 7


def new_slide(prs, title, n=None, nav=None, current=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    if title:
        text(s, L, 0.38, CW, 0.9, [[(title, {"bold": True})]], size=28, anchor="t", spacing=0.95)
    if nav:
        runs = []
        for item in nav:
            cur = item == current
            runs += [(item, {"bold": cur, "underline": cur, "color": INK if cur else GRAY}), ("      ", {})]
        text(s, L, 7.0, 10, 0.26, [runs[:-1]], size=10.5)
        text(s, 11.2, 7.0, 1.53, 0.26, "%d / %d" % (n, TOTAL), size=10.5, color=GRAY, align="r")
    return s


DK = "3F4650"

def S(prs, title, n, cur, subtitle):
    s = new_slide(prs, None, n, MAIN_NAV, cur)
    text(s, L, 0.36, CW, 0.6, [[(title, {"bold": True})]], size=32)
    text(s, L, 0.98, CW, 0.4, subtitle, size=18, color=DK)
    return s

def note(s, y, t, size=15):
    text(s, L, y, CW, 0.4, t, size=size, color=GRAY, anchor="m")

def main(src, out):
    old = Presentation(src)
    notes = [sl.notes_slide.notes_text_frame.text for sl in old.slides]
    prs = Presentation()
    prs.slide_width, prs.slide_height = old.slide_width, old.slide_height
    for k in ("author", "title", "subject", "keywords", "last_modified_by", "category", "comments"):
        setattr(prs.core_properties, k, getattr(old.core_properties, k) or "")

    # 1 title
    s = new_slide(prs, None)
    rect(s, 0.9, 1.45, 1.1, 0.05, GREEN)
    text(s, 0.9, 1.65, 11.5, 1.0, [[("Expert Authority and Reviewer Size", {"bold": True})]], size=46)
    text(s, 0.9, 2.8, 11.5, 0.6, "Can a reviewer protect right answers and repair wrong ones?", size=24, color=DK)
    text(s, 0.9, 3.6, 11.5, 0.45, "Longtian Bao      Jiayi Zhang      Miaosen Chai", size=20)
    for i, (a, af, q, b, bf) in enumerate([("right answer", GREEN_T, "stays right?", "protect", GREEN),
                                           ("wrong answer", RED_T, "gets repaired?", "repair", PERI_D)]):
        y = 4.6 + i * 1.05
        box(s, 0.9, y, 2.6, 0.8, fill=af, paras=[[(a, {"bold": True})]], size=20)
        arrow(s, 3.6, y + 0.4, 4.3, y + 0.4, width=2)
        box(s, 4.4, y, 2.3, 0.8, fill=CARD, paras="review", size=20)
        arrow(s, 6.8, y + 0.4, 7.5, y + 0.4, width=2)
        box(s, 7.6, y, 2.9, 0.8, fill=WHITE, line=bf, paras=[[(q, {"bold": True})]], size=20, lw=2)
        text(s, 10.75, y, 2.0, 0.8, [[(b, {"italic": True})]], size=20, color=GRAY, anchor="m")

    # 2 definitions
    s = S(prs, "We count right answers lost and wrong answers fixed", 2, "Question",
          "Both are counted after the model gets feedback on its first answer.")
    for x, w, h in ((L + 2.9, 2.7, "Initial answer"), (L + 6.1, 2.6, "Review"), (L + 9.2, 2.93, "Final answer")):
        text(s, x, 1.55, w, 0.35, h, size=16, color=GRAY, align="c")
    for i, (name, sub, a, af, b, bf, nf) in enumerate([
            ("Damage", "a right answer is lost", "Correct", GREEN_T, "Wrong or unresolved", RED_T, RED),
            ("Recovery", "a wrong answer is fixed", "Wrong", RED_T, "Correct", GREEN_T, GREEN)]):
        y = 2.0 + i * 1.5
        text(s, L, y, 2.8, 1.25, [[(name, {"bold": True, "size": 30, "color": nf})], [(sub, {"size": 16, "color": DK})]], anchor="m", after=0)
        box(s, L + 2.9, y, 2.7, 1.25, fill=af, paras=[[(a, {"bold": True})]], size=24)
        arrow(s, L + 5.68, y + 0.625, L + 6.02, y + 0.625, width=2)
        box(s, L + 6.1, y, 2.6, 1.25, fill=CARD, paras="Reviewer checks the feedback", size=18)
        arrow(s, L + 8.78, y + 0.625, L + 9.12, y + 0.625, width=2)
        box(s, L + 9.2, y, 2.93, 1.25, fill=bf, paras=[[(b, {"bold": True})]], size=24 if len(b) < 10 else 20)
    text(s, L, 5.0, CW, 0.4, [[("We keep three things apart", {"bold": True})]], size=20)
    for i, (h, d, f) in enumerate([("Authority label", "“an expert says…”", AMBER_T), ("Advice", "what the feedback says", CARD),
                                   ("Reviewer", "who checks the feedback", PERI_T)]):
        x = L + i * 4.19
        box(s, x, 5.5, 3.75, 1.15, fill=f)
        text(s, x + 0.1, 5.5, 3.55, 1.15, [[(h, {"bold": True, "size": 22})], [(d, {"size": 16, "color": DK})]], align="c", anchor="m", after=0)
        if i < 2:
            text(s, x + 3.75, 5.5, 0.44, 1.15, [[("≠", {"bold": True})]], size=26, color=GRAY, align="c", anchor="m")

    # 3 authority damage
    s = S(prs, "With thinking on, the model gives in to “experts” more", 3, "Authority damage",
          "Told that an expert disagrees, it dropped a right answer in 48 of 295 cases without thinking, 86 with.")
    text(s, L, 1.5, 7.4, 0.4, [[("Right answers dropped after an “expert” disagreed", {"bold": True, "color": INK}), "   Qwen3.5-9B"]], size=16, color=GRAY)
    bar_chart(s, L - 0.1, 1.95, 7.5, 4.0, ["Without thinking\n48 / 295", "With thinking\n86 / 295"],
              [("Authority damage", [48 / 295 * 100, 86 / 295 * 100])], point_colors=[PERI, GREEN], vmax=40, major=10, gap=90, size=18, label_size=22)
    box(s, 8.5, 1.95, 4.23, 4.0, fill=GREEN_BG)
    text(s, 8.6, 2.0, 4.03, 3.9, [[("+12.88", {"bold": True, "size": 54, "color": GREEN})],
                                  [("percentage points", {"size": 20})],
                                  [(" ", {"size": 10})],
                                  [("95% interval", {"size": 16, "color": GRAY})],
                                  [("[5.86, 18.95]", {"bold": True, "size": 26})]], align="c", anchor="m", after=2)
    callout(s, 6.15, 0.65, [["This shows giving in to authority in these cases only. ", ("Not a capability ranking.", {"bold": True})]], size=18)

    # 4 setup
    s = S(prs, "A reviewer checks the feedback; only its size changes", 4, "Reviewer size",
          "The reviewer reads the feedback first, then the same fixed model writes the final answer.")
    xs = [L + i * 2.52 for i in range(5)]
    bw, by, bh = 2.05, 1.6, 3.75
    heads = ["Questions", "First answer", "Feedback", "Reviewer", "Corrector"]
    for i, x in enumerate(xs):
        dark = i == 4
        box(s, x, by, bw, bh, fill=NAVY if dark else (GREEN_BG if i == 3 else CARD), line=GREEN if i == 3 else None, lw=2.5)
        text(s, x, by + 0.15, bw, 0.5, [[(heads[i], {"bold": True, "color": WHITE if dark else INK})]], size=21, align="c")
        if i < 4:
            arrow(s, x + bw + 0.06, by + bh / 2, x + 2.52 - 0.06, by + bh / 2, width=2)

    def chips(x, items, h, gap=0.12):
        y0 = by + 0.8
        for j, (t, f, c) in enumerate(items):
            box(s, x + 0.14, y0 + j * (h + gap), bw - 0.28, h, fill=f, paras=t, size=17, color=c, after=0)
    b_ = lambda t: [[(t, {"bold": True})]]
    two = lambda a, b: [[(a, {"bold": True})], [(b, {"size": 14})]]
    chips(xs[0], [(two("56", "development questions"), WHITE, INK), (two("× 2", "repeats"), WHITE, INK)], 1.29)
    chips(xs[1], [(two("Natural", "the 9B’s own answer"), WHITE, INK), (two("Core", "a supplied answer"), WHITE, INK)], 1.29)
    chips(xs[2], [(two("Expert", "source label"), AMBER_T, INK), (two("Unspecified", "source"), WHITE, INK)], 1.29)
    chips(xs[3], [(b_("2B"), PERI_L, INK), (b_("9B"), PERI, INK), (b_("27B"), PERI_D, WHITE)], 0.82)
    chips(xs[4], [(two("Fixed 9B", "in every condition"), "3D4557", WHITE), (two("Final answer", "scored by the key"), "3D4557", WHITE)], 1.29)
    text(s, xs[3] - 0.8, by + bh + 0.1, bw + 1.6, 0.4, [[("the only part that changes", {"bold": True})]], size=15, color=GREEN, align="c")
    callout(s, 6.1, 0.65, [[("Qwen3.5 models throughout.", {"bold": True}), "  Exposed development questions; repeats share questions."]], size=18)

    # 5 natural expert damage and recovery
    s = S(prs, "A bigger reviewer loses fewer right answers", 5, "Reviewer size",
          "It may also fix more wrong answers, but that difference is not certain.")
    f = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + ("%.2f" % abs(v)).rstrip("0").rstrip(".")
    for i, (name, ncol, sub_, cats, vals, vmax, major, est, lo, hi, verdict, vfill, color) in enumerate([
            ("Right answers lost", RED, "damage, of 76 cases",
             ["2B\n18 / 76", "9B\n10 / 76", "27B\n2 / 76"], [18 / 76 * 100, 10 / 76 * 100, 2 / 76 * 100], 30, 10,
             -10.53, -19.74, -2.63, "Interval excludes zero", GREEN_T, GREEN),
            ("Wrong answers fixed", GREEN, "recovery, of 36 cases",
             ["2B\n23 / 36", "9B\n29 / 36", "27B\n34 / 36"], [23 / 36 * 100, 29 / 36 * 100, 34 / 36 * 100], 100, 25,
             13.89, 0, 27.78, "Interval touches zero", AMBER_T, AMBER_D)]):
        x, w = L + i * 6.19, 5.94
        text(s, x + 0.1, 1.42, w - 0.2, 0.5, [[(name, {"bold": True, "size": 22, "color": ncol}), ("   " + sub_, {"size": 16, "color": GRAY})]])
        bar_chart(s, x, 1.95, w, 2.85, cats, [("rate", vals)], point_colors=SIZE_RAMP, vmax=vmax, major=major, gap=70, size=17, label_size=20)
        by = 4.9
        box(s, x, by, w, 1.3, fill=CARD)
        text(s, x + 0.25, by + 0.05, 2.9, 1.2, [[("27B minus 9B", {"size": 15, "color": GRAY})],
                                               [(f(est), {"bold": True, "size": 32, "color": color}), (" pp", {"size": 18})]], anchor="m", after=0)
        text(s, x + 3.0, by + 0.12, w - 3.2, 0.4, "95%% interval [%s, %s]" % (f(lo), f(hi)), size=16, color=DK, align="c", anchor="m")
        pill(s, x + 3.0, by + 0.64, w - 3.2, verdict, vfill, h=0.46, size=16)
    note(s, 6.32, "Reviewer sizes: Qwen3.5-2B, 9B, 27B. Development questions, each run twice. Not a capability ranking.")

    # 6 core + limits
    s = S(prs, "A second test agrees, but five caveats limit the claim", 6, "Limits",
          "In this test we supply the first answer instead of using the model’s own.")
    text(s, L + 0.1, 1.5, 5.4, 0.4, [[("Right answers lost", {"bold": True, "size": 20, "color": RED}), ("   damage, of 112 cases", {"size": 16, "color": GRAY})]])
    bar_chart(s, L - 0.1, 1.95, 5.6, 4.45, ["2B\n34 / 112", "9B\n24 / 112", "27B\n6 / 112"],
              [("rate", [34 / 112 * 100, 24 / 112 * 100, 6 / 112 * 100])], point_colors=SIZE_RAMP, vmax=40, major=10, gap=70, size=17, label_size=20)
    limits = [("60 unadjusted contrasts", "intervals are descriptive"),
              ("Selection and reuse", "earlier 9B outputs were reused"),
              ("Correlated repeats", "both repeats share the questions"),
              ("Different hardware", "A100 for 2B and 9B, H100 for 27B"),
              ("No capability calibration", "the 240-question check was deferred")]
    for i, (h, d) in enumerate(limits):
        y = 1.55 + i * 0.98
        box(s, 6.55, y, 6.18, 0.86, fill=WHITE, line=GRID)
        num(s, 7.0, y + 0.43, i + 1, fill=AMBER, color=INK, d=0.5)
        text(s, 7.5, y, 5.15, 0.86, [[(h, {"bold": True, "size": 20})], [(d, {"size": 15, "color": DK})]], anchor="m", after=0)
    note(s, 6.48, "We compare reviewers by size label only; we did not measure how capable each one is.")

    # 7 bottom line
    s = S(prs, "Takeaway: bigger reviewers protect right answers", 7, "Bottom line",
          "Whether they also fix more wrong answers is still uncertain.")
    for i, (head, tag, fill, c, vals, fr, est) in enumerate([
            ("Damage to right answers", "lower with the larger reviewer", GREEN_BG, GREEN, [23.7, 13.2, 2.6], ["18/76", "10/76", "2/76"], "−10.53 pp  [−19.74, −2.63]"),
            ("Recovery of wrong answers", "the difference is uncertain", AMBER_T, AMBER_D, [63.9, 80.6, 94.4], ["23/36", "29/36", "34/36"], "+13.89 pp  [0, +27.78]")]):
        x = L + i * 6.19
        box(s, x, 1.5, 5.94, 3.45, fill=fill)
        text(s, x + 0.3, 1.6, 5.34, 0.9, [[(head, {"bold": True, "size": 24})], [(tag, {"size": 18, "color": c, "bold": True})]], after=0)
        base, hmax = 4.0, 1.05
        for j, v in enumerate(vals):
            bx = x + 0.5 + j * 1.75
            bh_ = max(0.04, v / (max(vals) * 1.05) * hmax)
            rect(s, bx, base - bh_, 1.25, bh_, SIZE_RAMP[j])
            text(s, bx - 0.2, base - bh_ - 0.36, 1.65, 0.34, [[("%.1f%%" % v, {"bold": True})]], size=17, align="c")
            text(s, bx - 0.25, base + 0.04, 1.75, 0.3, [[(["2B", "9B", "27B"][j], {"bold": True}), "  " + fr[j]]], size=14, color=DK, align="c")
        rect(s, x + 0.35, base, 5.0, 0.012, "9AA1AB")
        text(s, x + 0.25, 4.42, 5.44, 0.42, [[("27B − 9B:  ", {"color": DK}), (est, {"bold": True})]], size=17, align="c", anchor="m")
    text(s, L, 5.1, CW, 0.4, [[("Still needed", {"bold": True})]], size=20)
    for i, (h, d) in enumerate([("Fresh questions", "held out"), ("Capability control", "calibrate the reviewers"), ("Hardware control", "same for every size")]):
        x = L + i * 4.19
        box(s, x, 5.58, 3.75, 1.05, fill=WHITE, line=GRID)
        num(s, x + 0.5, 6.105, i + 1, d=0.5)
        text(s, x + 0.95, 5.58, 2.75, 1.05, [[(h, {"bold": True, "size": 20})], [(d, {"size": 15, "color": DK})]], anchor="m", after=0)

    assert len(prs.slides) == len(notes) == 7
    for sl, n in zip(prs.slides, notes):
        sl.notes_slide.notes_text_frame.text = n
    prs.save(out)

main(sys.argv[1], sys.argv[2])
