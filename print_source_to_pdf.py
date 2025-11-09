#!/usr/bin/env python3
"""
print_source_to_pdf.py

Export Python source to a PDF with:
- Pygments syntax highlighting (neat colors)
- Line numbers
- Token-aware wrapping (colors preserved)
- Continuation marks for wrapped lines (gutter symbol)
- Cross-platform monospace font detection (Consolas/Menlo/DejaVu/Courier)
- Indentation and tabs preserved

Usage:
    python print_source_to_pdf.py [input.py] [output.pdf]

Without args, defaults to:
    input  = gitlab_mr_fetcher.py
    output = gitlab_mr_fetcher.pdf
"""

import os
import sys
from pathlib import Path
from typing import List, Tuple

from reportlab.lib import colors
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token


# --------------------------- Config ---------------------------
TAB_SPACES = 4
FONT_SIZE = 9
LINE_HEIGHT = FONT_SIZE + 3
MARGIN_L = 28          # left page margin (pt)
MARGIN_R = 20          # right page margin (pt)
MARGIN_T = 36          # top margin (pt)
MARGIN_B = 32          # bottom margin (pt)
GUTTER_W = 42          # width for line numbers/marks (pt)
CONT_MARK = ">"        # continuation mark for wrapped physical lines (ASCII-safe)

# Pygments token family -> color mapping (tuned “neat” colors)
TOKEN_COLORS = {
    "Keyword":      colors.Color(0.10, 0.10, 0.80),
    "Name.Function":colors.Color(0.00, 0.45, 0.00),
    "Name.Class":   colors.Color(0.00, 0.30, 0.55),
    "Name.Decorator":colors.Color(0.50, 0.00, 0.50),
    "String":       colors.Color(0.60, 0.20, 0.00),
    "Number":       colors.Color(0.60, 0.00, 0.00),
    "Comment":      colors.grey,
    "Operator":     colors.black,
    "Punctuation":  colors.black,
    "Text":         colors.black,
}


# ---------------------- Font registration --------------------
def register_monospace_font() -> str:
    """Register a cross-platform monospace font and return its ReportLab name."""
    candidates = [
        # Windows
        r"C:\Windows\Fonts\consola.ttf",     # Consolas
        r"C:\Windows\Fonts\cour.ttf",        # Courier New
        r"C:\Windows\Fonts\lucon.ttf",       # Lucida Console
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        # macOS
        "/System/Library/Fonts/Menlo.ttc",
        "/Library/Fonts/Menlo.ttc",
        "/Library/Fonts/Courier New.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            try:
                pdfmetrics.registerFont(TTFont("MonoFont", p))
                print(f"✅ Using font: {p}")
                return "MonoFont"
            except Exception:
                continue
    print("⚠️  No system monospace font found; falling back to Courier.")
    return "Courier"


# ---------------------- Token helpers ------------------------
def token_family(tok) -> str:
    """Map Pygments token to our color family name."""
    if tok in Token.Keyword:
        return "Keyword"
    if tok in Token.Name.Function:
        return "Name.Function"
    if tok in Token.Name.Class:
        return "Name.Class"
    if tok in Token.Name.Decorator:
        return "Name.Decorator"
    if tok in Token.String:
        return "String"
    if tok in Token.Number:
        return "Number"
    if tok in Token.Comment:
        return "Comment"
    if tok in Token.Operator:
        return "Operator"
    if tok in Token.Punctuation:
        return "Punctuation"
    return "Text"


def color_for(tok) -> colors.Color:
    return TOKEN_COLORS.get(token_family(tok), colors.black)


# ---------------------- Drawing routines ---------------------
def draw_header(c: canvas.Canvas, font_name: str, filename: str, page_w: float, page_h: float):
    c.setFont(font_name, FONT_SIZE + 1)
    c.setFillColor(colors.Color(0.05, 0.20, 0.55))
    c.drawString(MARGIN_L, page_h - MARGIN_T + 8, f"Python Source: {filename}")
    c.setFillColor(colors.black)


def draw_gutter_info(c: canvas.Canvas, y: float, line_no: int, is_continuation: bool, font_name: str):
    c.setFont(font_name, FONT_SIZE)
    if is_continuation:
        c.setFillColor(colors.grey)
        c.drawRightString(MARGIN_L + GUTTER_W - 6, y, CONT_MARK)
    else:
        c.setFillColor(colors.grey)
        c.drawRightString(MARGIN_L + GUTTER_W - 6, y, f"{line_no:4d}")
    c.setFillColor(colors.black)


def draw_token_run(c: canvas.Canvas, x: float, y: float, text: str, col: colors.Color, font_name: str) -> float:
    """Draw a colored text segment at (x,y); return width drawn."""
    if not text:
        return 0.0
    c.setFont(font_name, FONT_SIZE)
    c.setFillColor(col)
    c.drawString(x, y, text)
    return c.stringWidth(text, font_name, FONT_SIZE)


def wrap_and_draw_line(
    c: canvas.Canvas,
    font_name: str,
    line_no: int,
    tokens: List[Tuple[object, str]],
    content_x: float,
    y: float,
    max_w: float,
) -> float:
    """
    Draw a single logical line with token-aware wrapping.
    Returns the new y after drawing (may consume multiple physical lines).
    """
    x = content_x
    first_physical = True

    for tok, raw in tokens:
        txt = raw.replace("\t", " " * TAB_SPACES).replace("\r", "").replace("\n", "")
        if txt == "":
            continue

        parts = txt.split(" ")
        for i, segment in enumerate(parts):
            seg = segment if i == 0 else " " + segment
            seg_w = c.stringWidth(seg, font_name, FONT_SIZE)

            # wrap if needed
            if x + seg_w > content_x + max_w and x > content_x:
                # next physical line
                y -= LINE_HEIGHT
                draw_gutter_info(c, y, line_no, is_continuation=True, font_name=font_name)
                x = content_x

            # draw segment
            x += draw_token_run(c, x, y, seg, color_for(tok), font_name)

    # next logical line -> advance y once
    y -= LINE_HEIGHT
    return y


# ---------------------- Main export --------------------------
def export_source_to_pdf(source_path: str, output_path: str):
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Source file not found: {source_path}")

    font_name = register_monospace_font()
    page_w, page_h = A4

    c = canvas.Canvas(output_path, pagesize=A4)
    c.setTitle(os.path.basename(source_path))

    # Header and background
    draw_header(c, font_name, os.path.basename(source_path), page_w, page_h)
    c.setFillColorRGB(0.97, 0.97, 0.97)
    c.rect(MARGIN_L - 8, MARGIN_B - 6, page_w - (MARGIN_L + MARGIN_R) + 16, page_h - (MARGIN_T + MARGIN_B) + 10, fill=1, stroke=0)
    c.setFillColor(colors.black)

    content_x = MARGIN_L + GUTTER_W
    max_w = page_w - content_x - MARGIN_R

    # read and render
    with open(source_path, "r", encoding="utf-8", errors="replace", newline="") as f:
        lines = f.read().splitlines()  # drop \r/\n cleanly

    y = page_h - MARGIN_T - 8
    line_no = 1

    for line in lines:
        # tokenize per logical line
        token_stream = list(lex(line + "\n", PythonLexer()))  # ensure tokens close per line

        # page break if needed (at least two lines room: current + potential wrap)
        if y < MARGIN_B + LINE_HEIGHT * 2:
            c.showPage()
            draw_header(c, font_name, os.path.basename(source_path), page_w, page_h)
            c.setFillColorRGB(0.97, 0.97, 0.97)
            c.rect(MARGIN_L - 8, MARGIN_B - 6, page_w - (MARGIN_L + MARGIN_R) + 16, page_h - (MARGIN_T + MARGIN_B) + 10, fill=1, stroke=0)
            c.setFillColor(colors.black)
            y = page_h - MARGIN_T - 8

        # draw gutter line number
        draw_gutter_info(c, y, line_no, is_continuation=False, font_name=font_name)

        # draw content with token-aware wrapping
        y = wrap_and_draw_line(c, font_name, line_no, token_stream, content_x, y, max_w)
        line_no += 1

        # page break safety after advancing y
        if y < MARGIN_B + LINE_HEIGHT:
            c.showPage()
            draw_header(c, font_name, os.path.basename(source_path), page_w, page_h)
            c.setFillColorRGB(0.97, 0.97, 0.97)
            c.rect(MARGIN_L - 8, MARGIN_B - 6, page_w - (MARGIN_L + MARGIN_R) + 16, page_h - (MARGIN_T + MARGIN_B) + 10, fill=1, stroke=0)
            c.setFillColor(colors.black)
            y = page_h - MARGIN_T - 8

    c.save()
    print(f"✅ Export complete: {output_path}")


# ---------------------- CLI entry ----------------------------
if __name__ == "__main__":
    if len(sys.argv) == 1:
        default_in = "gitlab_mr_fetcher.py"
        default_out = "gitlab_mr_fetcher.pdf"
        if not os.path.exists(default_in):
            print("❌ No input specified and gitlab_mr_fetcher.py not found.")
            print("Usage: python print_source_to_pdf.py input.py output.pdf")
            sys.exit(1)
        print(f"ℹ️  Using defaults: {default_in} → {default_out}")
        src = default_in
        dst = default_out
    elif len(sys.argv) == 2:
        src = sys.argv[1]
        dst = os.path.splitext(src)[0] + ".pdf"
    else:
        src = sys.argv[1]
        dst = sys.argv[2]

    try:
        export_source_to_pdf(src, dst)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
