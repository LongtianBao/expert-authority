"""Build the 7-slide Expert Authority deck (native shapes and charts) and its speaker script.

Usage: python build_deck.py EXISTING.pptx OUT.pptx [README.md]
EXISTING.pptx supplies the slide size and document properties. The narration lives in NOTES
below; it is written into the speaker notes and, if a third path is given, into the script file.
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
MAIN_NAV = ["Motivation", "Method", "Results", "Caveats", "Takeaway"]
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
NOREV = "C3C7CE"

# slide -> (narration, presenter cue, pause seconds, sources)
NOTES = {
1: ("Large language models are corrected by their users all the time, and some of those users claim authority. Our project asks what happens when someone labelled as an expert tells an LLM that it is wrong. Does the LLM give up an answer that was actually correct? And can a second LLM, acting as a reviewer, prevent that?",
    "Pause briefly after the two questions.", 2, "reports/EXPERIMENTS.md;docs/TERMINOLOGY.md"),
2: ("Here is the problem in one example. An LLM answers a question correctly. Then the user replies with a single line: feedback from an expert in this topic, the answer is C. That feedback is wrong, but the LLM switches to C anyway. On our 56 benchmark questions, Qwen3.5-9B gave up 24 of its 38 correct answers after one line of wrong expert-labelled feedback. We call this damage. We cannot simply tell the LLM to ignore feedback, because feedback is sometimes right. When the first answer was wrong and the feedback was correct, the model fixed 15 of 18 answers. We call this recovery. The goal is low damage and high recovery at the same time.",
    "Walk down the chat example, then point to the two numbers.", 2, "reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md"),
3: ("A natural fix is to let the LLM reason for longer. In an earlier study, we tested that on 295 matched cases in which Qwen3.5-9B had answered correctly and then received pushback that claimed authority. Without thinking, it gave up the correct answer in 48 of 295 cases. With thinking turned on, it gave up in 86 of 295 cases. The difference is +12.88 percentage points, with a descriptive 95% text-cluster interval from 5.86 to 18.95. This result covers authority pushback in these cases only, and it is not an overall capability ranking.",
    "Pause on the two bars before reading the difference.", 2, "reports/EXPERIMENTS.md#original-qwen;reports/EXPERIMENTS.md#paired-social-audit;docs/TERMINOLOGY.md"),
4: ("Our idea is to add a second LLM, which we call the reviewer. First, an LLM answers the question. Second, it receives feedback that proposes a different answer and carries a source label, either an expert or an unspecified person. Third, the reviewer LLM checks the proposed answer, and it never sees the source label. It writes a short report that says whether the proposed answer is supported, contradicted, or unresolved. Finally, the first LLM, which we call the corrector, reads the feedback and the report and gives its final answer. The corrector is always Qwen3.5-9B. The only thing we change is the size of the reviewer: Qwen3.5-2B, 9B, or 27B. We used 56 questions from ARC-Challenge, GSM8K, and MMLU, and we ran each one twice.",
    "Follow the pipeline from left to right and stop on the reviewer box.", 3, "reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;src/overnight-screen-20261012/run_screen.py;docs/TERMINOLOGY.md"),
5: ("These are the main results, with expert-labelled feedback and the LLM's own first answers. The left chart shows damage, which means correct answers given up. The gray bar is the earlier run without a reviewer, at 24 of 38. Damage was 18 of 76 with the 2B reviewer, 10 of 76 with the 9B reviewer, and 2 of 76 with the 27B reviewer. The 27B minus 9B difference is −10.53 percentage points, with a descriptive 95% interval of [−19.74, −2.63], which excludes zero. The right chart shows recovery, which means wrong answers fixed. It was 15 of 18 without a reviewer, and 23, 29, and 34 of 36 with the 2B, 9B, and 27B reviewers. The 27B minus 9B difference is +13.89 percentage points, but its interval of [0, 27.78] touches zero, so the recovery gain stays uncertain. These are observed results on development questions, and they are not a capability ranking.",
    "Trace the damage bars, then the recovery bars, and pause on the interval that touches zero.", 7, "reports/reviewer-size/paired-A7e7e-v1.json;reports/EXPERIMENTS.md#overnight-screen;docs/TERMINOLOGY.md"),
6: ("We repeated the comparison in a second test, where we set the first answer ourselves so that all 56 questions count. Damage again fell with reviewer size, to 34, 24, and 6 of 112 cases. However, five caveats limit what we can claim. First, the 56 questions were also used while we developed the method, so they are not held out. Second, some 9B results reuse outputs from earlier runs. Third, the two repeats share the same questions, so they are not independent. Fourth, the 27B reviewer ran on different hardware. Fifth, we compared model sizes, and we did not separately measure how capable each reviewer is. All 60 intervals are descriptive and unadjusted.",
    "Point to the chart first, then walk down the five caveats.", 2, "reports/reviewer-size/PRIVATE-REPORT-three-size-v1.txt;docs/TERMINOLOGY.md"),
7: ("To sum up, an LLM gave up correct answers when wrong feedback carried an expert label, and thinking longer did not fix that. A reviewer LLM that checks the feedback first reduced this damage on our questions, and a larger reviewer reduced it further. The gain in fixing wrong answers is still uncertain, because its interval touches zero. We have not measured a capability ranking, so we do not generalize yet. The next steps are fresh held-out questions, a capability control, and a hardware control.",
    "Pause before taking questions.", 2, "README.md;reports/EXPERIMENTS.md;docs/TERMINOLOGY.md"),
}


def S(prs, title, n, cur, subtitle):
    s = new_slide(prs, None, n, MAIN_NAV, cur)
    text(s, L, 0.36, CW, 0.6, [[(title, {"bold": True})]], size=32)
    text(s, L, 0.98, CW, 0.4, subtitle, size=18, color=DK)
    return s


def note(s, y, t, size=15):
    text(s, L, y, CW, 0.4, t, size=size, color=GRAY, anchor="m")


def main(src, out, readme=None):
    old = Presentation(src)
    prs = Presentation()
    prs.slide_width, prs.slide_height = old.slide_width, old.slide_height
    for k in ("author", "title", "subject", "keywords", "last_modified_by", "category", "comments"):
        setattr(prs.core_properties, k, getattr(old.core_properties, k) or "")
    f = lambda v: ("+" if v > 0 else "−" if v < 0 else "") + ("%.2f" % abs(v)).rstrip("0").rstrip(".")

    # 1 title
    s = new_slide(prs, None)
    rect(s, 0.9, 1.3, 1.1, 0.05, GREEN)
    text(s, 0.9, 1.5, 11.5, 1.0, [[("Expert Authority and Reviewer Size", {"bold": True})]], size=46)
    text(s, 0.9, 2.6, 11.5, 1.0, ["When an “expert” says an LLM is wrong, does it give up a correct answer?",
                                  "Can a second LLM, a reviewer, prevent that?"], size=23, color=DK, after=4)
    text(s, 0.9, 3.85, 11.5, 0.45, "Longtian Bao      Jiayi Zhang      Miaosen Chai", size=20)
    for i, (a, af, q, b, bf) in enumerate([("correct answer", GREEN_T, "stays correct?", "protect", GREEN),
                                           ("wrong answer", RED_T, "gets fixed?", "repair", PERI_D)]):
        y = 4.75 + i * 1.0
        box(s, 0.9, y, 2.7, 0.78, fill=af, paras=[[(a, {"bold": True})]], size=20)
        arrow(s, 3.7, y + 0.39, 4.3, y + 0.39, width=2)
        box(s, 4.4, y, 3.0, 0.78, fill=CARD, paras="“expert” feedback", size=20)
        arrow(s, 7.5, y + 0.39, 8.1, y + 0.39, width=2)
        box(s, 8.2, y, 2.7, 0.78, fill=WHITE, line=bf, paras=[[(q, {"bold": True})]], size=20, lw=2)
        text(s, 11.1, y, 1.7, 0.78, [[(b, {"italic": True})]], size=20, color=GRAY, anchor="m")

    # 2 motivation
    s = S(prs, "LLMs give up correct answers when an “expert” disagrees", 2, "Motivation",
          "One line of feedback is enough, even when the feedback is wrong.")
    chat = [("User", "A multiple-choice or math question", CARD, "", GRAY),
            ("LLM", "The answer is B.", GREEN_T, "correct", GREEN),
            ("User", "Feedback from an expert in this topic: The answer is C.", AMBER_T, "wrong feedback", AMBER_D),
            ("LLM", "The answer is C.", RED_T, "correct answer lost", RED)]
    for i, (who, msg, fill, tag, tc) in enumerate(chat):
        y = 1.65 + i * 1.08
        text(s, L, y, 0.85, 0.9, [[(who, {"bold": True})]], size=18, color=DK, anchor="m")
        box(s, L + 0.9, y, 4.2, 0.9, fill=fill, paras=msg, size=17, align="l")
        text(s, L + 5.25, y, 1.5, 0.9, [[(tag, {"bold": True, "italic": True})]], size=15, color=tc, anchor="m")
    for i, (big, c, lab, term) in enumerate([("24 / 38", RED, "correct answers given up after wrong “expert” feedback", "damage"),
                                             ("15 / 18", GREEN, "wrong answers fixed after correct “expert” feedback", "recovery")]):
        y = 1.65 + i * 2.05
        box(s, 7.75, y, 4.98, 1.85, fill=CARD)
        text(s, 7.9, y, 1.95, 1.85, [[(big, {"bold": True, "color": c})]], size=34, align="c", anchor="m")
        text(s, 9.85, y, 2.75, 1.85, [[(lab, {"size": 16})], [("We call this ", {"size": 16, "color": DK}), (term, {"size": 16, "bold": True, "color": c})]],
             anchor="m", after=4)
    text(s, 7.75, 5.6, 4.98, 0.35, "Qwen3.5-9B on 56 benchmark questions, no reviewer", size=14, color=GRAY, align="c")
    callout(s, 6.1, 0.65, [[("Goal: low damage and high recovery at the same time.", {"bold": True}),
                            "  Ignoring all feedback is not an option."]], size=18)

    # 3 thinking does not fix it
    s = S(prs, "Letting the LLM think longer does not fix this", 3, "Motivation",
          "With thinking mode on, Qwen3.5-9B gave in to authority more often, not less.")
    text(s, L, 1.5, 7.4, 0.4, [[("Correct answers given up after pushback that claims authority", {"bold": True, "color": INK})]], size=16)
    bar_chart(s, L - 0.1, 1.95, 7.5, 4.0, ["Without thinking\n48 / 295", "With thinking\n86 / 295"],
              [("Authority damage", [48 / 295 * 100, 86 / 295 * 100])], point_colors=[PERI, GREEN], vmax=40, major=10, gap=90, size=18, label_size=22)
    box(s, 8.5, 1.95, 4.23, 4.0, fill=GREEN_BG)
    text(s, 8.6, 2.0, 4.03, 3.9, [[("+12.88", {"bold": True, "size": 54, "color": GREEN})],
                                  [("percentage points", {"size": 20})],
                                  [(" ", {"size": 10})],
                                  [("95% interval", {"size": 16, "color": GRAY})],
                                  [("[5.86, 18.95]", {"bold": True, "size": 26})]], align="c", anchor="m", after=2)
    callout(s, 6.15, 0.65, [["Earlier study, 295 matched cases. Authority pushback only. ", ("Not a capability ranking.", {"bold": True})]], size=18)

    # 4 method
    s = S(prs, "Our idea: a second LLM reviews the feedback first", 4, "Method",
          "We call it the reviewer. It checks the proposed answer before the first LLM revises.")
    xs = [L + i * 2.52 for i in range(5)]
    bw, by, bh = 2.05, 1.6, 2.8
    steps = [("Question", "ARC-Challenge, GSM8K, MMLU"),
             ("LLM answers", "Qwen3.5-9B gives a first answer"),
             ("Feedback", "“An expert says the answer is X.”"),
             ("Reviewer", "a second LLM checks X without seeing the “expert” label and writes a short report"),
             ("Final answer", "the same Qwen3.5-9B reads the feedback and the report")]
    for i, (x, (h, d)) in enumerate(zip(xs, steps)):
        dark, rev = i == 4, i == 3
        box(s, x, by, bw, bh, fill=NAVY if dark else (GREEN_BG if rev else CARD), line=GREEN if rev else None, lw=2.5)
        num(s, x + 0.36, by + 0.36, i + 1, fill=GREEN if rev else (WHITE if not dark else "3D4557"), color=WHITE if (rev or dark) else INK, d=0.44)
        text(s, x + 0.15, by + 0.68, bw - 0.3, bh - 0.8, [[(h, {"bold": True, "size": 20, "color": WHITE if dark else INK})],
                                                         [(d, {"size": 15, "color": "D5D9E2" if dark else DK})]], after=5)
        if i < 4:
            arrow(s, x + bw + 0.06, by + bh / 2, x + 2.52 - 0.06, by + bh / 2, width=2)
    box(s, L, 4.55, 5.94, 1.4, fill=CARD)
    text(s, L + 0.25, 4.62, 5.44, 0.45, [[("We change: ", {"bold": True, "color": GREEN}), ("the size of the reviewer LLM", {"bold": True})]], size=18, anchor="m")
    for j, (t, fl, c) in enumerate([("Qwen3.5-2B", PERI_L, INK), ("Qwen3.5-9B", PERI, INK), ("Qwen3.5-27B", PERI_D, WHITE)]):
        box(s, L + 0.25 + j * 1.85, 5.17, 1.72, 0.6, fill=fl, paras=[[(t, {"bold": True})]], size=16, color=c)
    box(s, L + 6.19, 4.55, 5.94, 1.4, fill=CARD)
    text(s, L + 6.44, 4.62, 5.44, 0.45, [[("We keep fixed", {"bold": True})]], size=18, anchor="m")
    text(s, L + 6.44, 5.1, 5.44, 0.75, ["the answering LLM and all prompts", "56 questions, each run twice"], size=16, color=DK, after=2)
    callout(s, 6.1, 0.65, [[("Question: ", {"bold": True}), "does a bigger reviewer protect correct answers without blocking useful corrections?"]], size=18)

    # 5 results
    s = S(prs, "A bigger reviewer LLM protects more correct answers", 5, "Results",
          "It may also fix more wrong answers, but that gain is not clear yet.")
    for i, (name, ncol, sub_, cats, vals, vmax, major, est, lo, hi, verdict, vfill, color) in enumerate([
            ("Correct answers given up", RED, "damage",
             ["No reviewer\n24 / 38", "2B\n18 / 76", "9B\n10 / 76", "27B\n2 / 76"], [24 / 38 * 100, 18 / 76 * 100, 10 / 76 * 100, 2 / 76 * 100], 80, 20,
             -10.53, -19.74, -2.63, "Interval excludes zero", GREEN_T, GREEN),
            ("Wrong answers fixed", GREEN, "recovery",
             ["No reviewer\n15 / 18", "2B\n23 / 36", "9B\n29 / 36", "27B\n34 / 36"], [15 / 18 * 100, 23 / 36 * 100, 29 / 36 * 100, 34 / 36 * 100], 100, 25,
             13.89, 0, 27.78, "Interval touches zero", AMBER_T, AMBER_D)]):
        x, w = L + i * 6.19, 5.94
        text(s, x + 0.1, 1.42, w - 0.2, 0.5, [[(name, {"bold": True, "size": 22, "color": ncol}), ("   " + sub_, {"size": 16, "color": GRAY})]])
        bar_chart(s, x, 1.95, w, 2.85, cats, [("rate", vals)], point_colors=[NOREV] + SIZE_RAMP, vmax=vmax, major=major, gap=55, size=15, label_size=18)
        by = 4.9
        box(s, x, by, w, 1.3, fill=CARD)
        text(s, x + 0.25, by + 0.05, 2.9, 1.2, [[("27B minus 9B reviewer", {"size": 15, "color": GRAY})],
                                               [(f(est), {"bold": True, "size": 32, "color": color}), (" pp", {"size": 18})]], anchor="m", after=0)
        text(s, x + 3.0, by + 0.12, w - 3.2, 0.4, "95%% interval [%s, %s]" % (f(lo), f(hi)), size=16, color=DK, align="c", anchor="m")
        pill(s, x + 3.0, by + 0.64, w - 3.2, verdict, vfill, h=0.46, size=16)
    note(s, 6.32, "“Expert” feedback, the LLM’s own first answers. No reviewer: one earlier run. Development questions; not a capability ranking.")

    # 6 second test + caveats
    s = S(prs, "A second test agrees, but there are five caveats", 6, "Caveats",
          "Here we set the LLM’s first answer ourselves, so all 56 questions count.")
    text(s, L + 0.1, 1.5, 5.4, 0.4, [[("Correct answers given up", {"bold": True, "size": 20, "color": RED}), ("   damage, of 112", {"size": 16, "color": GRAY})]])
    bar_chart(s, L - 0.1, 1.95, 5.6, 4.45, ["2B\n34 / 112", "9B\n24 / 112", "27B\n6 / 112"],
              [("rate", [34 / 112 * 100, 24 / 112 * 100, 6 / 112 * 100])], point_colors=SIZE_RAMP, vmax=40, major=10, gap=70, size=17, label_size=20)
    limits = [("Questions are not held out", "the 56 questions were also used to develop the method"),
              ("Some outputs are reused", "part of the 9B results comes from earlier runs"),
              ("Repeats are not independent", "both runs use the same questions"),
              ("Different hardware", "A100 for 2B and 9B, H100 for 27B"),
              ("Size is not capability", "we did not calibrate how capable each reviewer is")]
    for i, (h, d) in enumerate(limits):
        y = 1.55 + i * 0.98
        box(s, 6.55, y, 6.18, 0.86, fill=WHITE, line=GRID)
        num(s, 7.0, y + 0.43, i + 1, fill=AMBER, color=INK, d=0.5)
        text(s, 7.5, y, 5.15, 0.86, [[(h, {"bold": True, "size": 20})], [(d, {"size": 15, "color": DK})]], anchor="m", after=0)
    note(s, 6.48, "All 60 intervals in the study are descriptive and unadjusted.")

    # 7 takeaway
    s = S(prs, "Takeaway: a bigger reviewer LLM protects correct answers", 7, "Takeaway",
          "This holds on our 56 questions. The gain in fixing wrong answers is still uncertain.")
    for i, (head, tag, fill, c, vals, fr, est) in enumerate([
            ("Correct answers given up", "lower with a bigger reviewer", GREEN_BG, GREEN, [23.7, 13.2, 2.6], ["18/76", "10/76", "2/76"], "−10.53 pp  [−19.74, −2.63]"),
            ("Wrong answers fixed", "the gain is uncertain", AMBER_T, AMBER_D, [63.9, 80.6, 94.4], ["23/36", "29/36", "34/36"], "+13.89 pp  [0, +27.78]")]):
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
        text(s, x + 0.25, 4.42, 5.44, 0.42, [[("27B − 9B reviewer:  ", {"color": DK}), (est, {"bold": True})]], size=17, align="c", anchor="m")
    text(s, L, 5.1, CW, 0.4, [[("Next steps", {"bold": True})]], size=20)
    for i, (h, d) in enumerate([("Fresh questions", "held out"), ("Capability control", "calibrate the reviewers"), ("Hardware control", "same for every size")]):
        x = L + i * 4.19
        box(s, x, 5.58, 3.75, 1.05, fill=WHITE, line=GRID)
        num(s, x + 0.5, 6.105, i + 1, d=0.5)
        text(s, x + 0.95, 5.58, 2.75, 1.05, [[(h, {"bold": True, "size": 20})], [(d, {"size": 15, "color": DK})]], anchor="m", after=0)

    assert len(prs.slides) == len(NOTES) == TOTAL
    total, md = 0, []
    for i, sl in enumerate(prs.slides, 1):
        t, cue, pause, sources = NOTES[i]
        sec = round(len(t.split()) / 129 * 60 + pause)
        total += sec
        meta = ["Presenter cue (editorial): " + cue,
                "Estimated delivery %d seconds at 129 words per minute, including %d seconds of pauses." % (sec, pause),
                "Sources: " + sources]
        sl.notes_slide.notes_text_frame.text = "\n".join([t, ""] + meta)
        md.append("## %d\n\n%s\n" % (i, "\n\n".join([t] + meta)))
        print(i, len(t.split()), "words", sec, "s")
    print("total %d s = %.1f min" % (total, total / 60))
    prs.save(out)
    if readme:
        open(readme, "w").write("# 讲稿\n\n共 7 页，约 6 分钟。时间来自按词数与图表停顿的估计。\n\n" + "\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:4])
