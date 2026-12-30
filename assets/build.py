"""Draws the profile header. Edit STORY, then run:

    uv run --with fonttools --with uharfbuzz assets/build.py path/to/Inter.ttf

Inter (variable, SIL Open Font License): https://github.com/google/fonts/tree/main/ofl/inter
Text becomes outlines, so it looks the same everywhere and its weight can animate.
"""
import sys
from html import escape
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.basePen import decomposeQuadraticSegment
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

# (sentence, date people could first use it; None = background or not there yet)
STORY = [
    ("I lead technical programs across platform, AI and customer data. Most of the job is "
     "finding out what is actually true, so I build tools for it.", None),
    ("Jira Peek puts the ticket beside your terminal.", "8 September 2026"),
    ("so-far turns an epic into one paragraph.", "23 December 2026"),
    ("pick-llm picks the cheapest model that can do the job.", "27 December 2026"),
    ("Kept checks AI updates against your notes.", "29 December 2026"),
    ("Replacing the status meeting is still unproven.", None),
]
START = "Before September 2026"
WIDTH, MARGIN, SIZE, LEADING, SMALL = 880, 24, 37, 56, 19
LIGHT, BOLD = 300, 700
FIRST, STEP, MORPH = 1.4, 1.5, 0.9  # seconds
THEMES = {
    "light": dict(ink="#0d1117", soft="#59636e"),
    "dark": dict(ink="#f0f6fc", soft="#9198a1"),
}

FONT = sys.argv[1]
tt = TTFont(FONT)
UPM = tt["head"].unitsPerEm
face = hb.Face(hb.Blob.from_file_path(FONT))
fonts, glyphsets = {}, {}
for w in (LIGHT, BOLD):
    fonts[w] = hb.Font(face)
    fonts[w].set_variations({"wght": w, "opsz": 32})
    glyphsets[w] = tt.getGlyphSet(location={"wght": w, "opsz": 32})


def shape(text, weight):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(fonts[weight], buf)
    order = tt.getGlyphOrder()
    return [(order[i.codepoint], p.x_advance) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def width(text, weight, size):
    return sum(a for _, a in shape(text, weight)) * size / UPM


def outline(text, weight, x, y, size):
    """Path data that only uses M, L, Q and Z, so two weights always match point for point."""
    k, out = size / UPM, []
    for name, advance in shape(text, weight):
        def pt(p):
            return f"{x + p[0] * k:.1f} {y - p[1] * k:.1f}"
        pen = DecomposingRecordingPen(glyphsets[weight])
        glyphsets[weight][name].draw(pen)
        for op, args in pen.value:
            if op == "moveTo":
                out.append("M" + pt(args[0]))
            elif op == "lineTo":
                out.append("L" + pt(args[0]))
            elif op == "qCurveTo":
                if args[-1] is None:  # contour with no on-curve point
                    off = args[:-1]
                    s = ((off[-1][0] + off[0][0]) / 2, (off[-1][1] + off[0][1]) / 2)
                    out.append("M" + pt(s))
                    args = (*off, s)
                for c, e in decomposeQuadraticSegment(args):
                    out.append(f"Q{pt(c)} {pt(e)}")
            elif op == "closePath":
                out.append("Z")
        x += advance * k
    return "".join(out)


def commands(d):
    return [c for c in d if c.isalpha()]


def layout():
    """Break lines once, at the final weights, so nothing jumps to another line."""
    lines, x = [[]], 0
    for i, (sentence, date) in enumerate(STORY):
        weight = BOLD if date else LIGHT
        for word in sentence.split():
            w = width(word, weight, SIZE)
            if x and x + w > WIDTH - 2 * MARGIN:
                lines.append([])
                x = 0
            if lines[-1] and lines[-1][-1][0] == i:
                lines[-1][-1][1] += " " + word
            else:
                lines[-1].append([i, word])
            x += w + width(" ", weight, SIZE)
    return lines


def positions(line, step):
    """Run start positions on a line once `step` sentences have turned bold."""
    dated = [i for i, s in enumerate(STORY) if s[1]]
    x, out = MARGIN, []
    for i, text in line:
        w = BOLD if i in dated[:step] else LIGHT
        out.append((x, w))
        x += width(text + " ", w, SIZE)
    return out


def build(theme, animated):
    dated = [i for i, s in enumerate(STORY) if s[1]]
    n = len(dated)
    total = FIRST + STEP * (n - 1) + MORPH
    lines = layout()
    height = 20 + LEADING * len(lines) + 62
    body = []
    for row, line in enumerate(lines):
        y = 20 + SIZE + row * LEADING
        steps = [positions(line, s) for s in range(n + 1)]
        for r, (i, text) in enumerate(line):
            ds = [outline(text, st[r][1], st[r][0], y, SIZE) for st in steps]
            assert all(commands(d) == commands(ds[0]) for d in ds), text
            fill = "ink" if STORY[i][1] else "soft"
            anims = ""
            if animated and len(set(ds)) > 1:
                values, times = [ds[0]], [0.0]
                for s in range(n):
                    if ds[s] != ds[s + 1]:
                        t = FIRST + STEP * s
                        values += [ds[s], ds[s + 1]]
                        times += [t / total, (t + MORPH) / total]
                if times[-1] < 1:
                    values.append(ds[-1])
                    times.append(1)
                ease = ";".join([".3 0 .2 1"] * (len(values) - 1))
                anims = (f'<animate attributeName="d" dur="{total}s" calcMode="spline" keySplines="{ease}" '
                         f'keyTimes="{";".join(f"{t:.4f}" for t in times)}" values="{";".join(values)}"/>')
            body.append(f'<path class="{fill}" d="{ds[-1]}">{anims}</path>')
    foot = height - 20
    x = MARGIN
    for text, w, cls in (("Bold works today.", BOLD, "ink"), ("The rest is background, or not there yet.", LIGHT, "soft")):
        body.append(f'<path class="{cls}" d="{outline(text, w, x, foot, SMALL)}"/>')
        x += width(text + " ", w, SMALL)
    dates = [START] + [STORY[i][1] for i in dated]
    for s, date in enumerate(dates):
        last = s == n
        if not animated and not last:
            continue
        d = outline(date, LIGHT, WIDTH - MARGIN - width(date, LIGHT, SMALL), foot, SMALL)
        a = ""
        if animated:
            on = 0 if s == 0 else FIRST + STEP * (s - 1)
            if last:
                a = f'<animate attributeName="opacity" dur="{on}s" values="0;0"/>'
            else:
                a = f'<set attributeName="opacity" to="1" begin="{on}s" dur="{FIRST + STEP * s - on}s"/>'
        body.append(f'<path class="soft" opacity="{int(last)}" d="{d}">{a}</path>')
    c = THEMES[theme]
    label = escape(" ".join(s for s, _ in STORY))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{label}">'
            f'<style>.ink{{fill:{c["ink"]}}}.soft{{fill:{c["soft"]}}}</style>{"".join(body)}</svg>\n')


here = Path(__file__).parent
for theme in THEMES:
    for animated in (True, False):
        out = here / f"story-{theme}{'' if animated else '-still'}.svg"
        out.write_text(build(theme, animated))
        print(out.name, out.stat().st_size // 1024, "KB")
