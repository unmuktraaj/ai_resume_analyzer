import html
import re
from collections import Counter

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph
from docx.text.run import Run

MAX_BLOCKS = 800
HEX = re.compile(r"^[0-9A-Fa-f]{6}$")
FONT_OK = re.compile(r"^[A-Za-z0-9 \-]{1,40}$")
ALIGN = {
    WD_ALIGN_PARAGRAPH.CENTER: "center",
    WD_ALIGN_PARAGRAPH.RIGHT: "right",
    WD_ALIGN_PARAGRAPH.JUSTIFY: "justify",
}


class PreviewError(Exception):
    """Raised when a Word file cannot be previewed."""


def _from_style(style, getter):
    seen = 0
    while style is not None and seen < 10:
        try:
            value = getter(style)
        except Exception:
            value = None
        if value is not None:
            return value
        style = style.base_style
        seen += 1
    return None


def _run_value(run, paragraph, run_getter, style_getter):
    value = None
    try:
        value = run_getter(run)
    except Exception:
        value = None
    if value is None and run.style is not None:
        value = _from_style(run.style, style_getter)
    if value is None:
        value = _from_style(paragraph.style, style_getter)
    return value


def _too_light(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) > 215


def _skill_pattern(skills):
    names = sorted({s.strip() for s in skills if s and s.strip()}, key=len, reverse=True)
    if not names:
        return None
    alternatives = "|".join(re.escape(n) for n in names)
    return re.compile(
        rf"(?<![A-Za-z0-9])(?:{alternatives})(?![A-Za-z0-9+#])", re.IGNORECASE
    )


def _text_html(text, pattern):
    """Escape text; wrap added skills in <mark>. Every piece is escaped."""
    pieces, last = [], 0
    if pattern is not None:
        for m in pattern.finditer(text):
            pieces.append(html.escape(text[last:m.start()]))
            pieces.append('<mark class="added">' + html.escape(m.group(0)) + "</mark>")
            last = m.end()
    pieces.append(html.escape(text[last:]))
    return "".join(pieces).replace("\n", "<br>").replace("\t", "&emsp;")


def _render_run(run, paragraph, pattern):
    text = run.text
    if not text:
        return ""
    css = []
    bold = _run_value(run, paragraph, lambda r: r.bold, lambda s: s.font.bold)
    italic = _run_value(run, paragraph, lambda r: r.italic, lambda s: s.font.italic)
    underline = _run_value(run, paragraph, lambda r: r.underline, lambda s: s.font.underline)
    size = _run_value(run, paragraph, lambda r: r.font.size, lambda s: s.font.size)
    name = _run_value(run, paragraph, lambda r: r.font.name, lambda s: s.font.name)
    color = _run_value(run, paragraph, lambda r: r.font.color.rgb, lambda s: s.font.color.rgb)
    if bold:
        css.append("font-weight:700")
    if italic:
        css.append("font-style:italic")
    if underline:
        css.append("text-decoration:underline")
    if size is not None:
        pt = max(6.0, min(40.0, float(size.pt)))
        css.append(f"font-size:{pt:g}pt")
    if name and FONT_OK.match(name):
        css.append(f"font-family:'{name}',Calibri,Arial,sans-serif")
    if color is not None:
        hex_color = str(color)
        if HEX.match(hex_color) and not _too_light(hex_color):
            css.append(f"color:#{hex_color}")
    inner = _text_html(text, pattern)
    return f'<span style="{";".join(css)}">{inner}</span>' if css else inner


def _is_bullet(paragraph) -> bool:
    p_pr = paragraph._p.pPr
    if p_pr is not None and p_pr.numPr is not None:
        return True
    name = (paragraph.style.name if paragraph.style is not None else "") or ""
    return name.lower().startswith("list")


BORDER_STYLES = {"single": "solid", "thick": "solid", "dotted": "dotted",
                 "dashed": "dashed", "double": "double"}


def _border_css(paragraph):
    p_pr = paragraph._p.pPr
    box = p_pr.find(qn("w:pBdr")) if p_pr is not None else None
    if box is None:
        return []
    css = []
    for side in ("top", "bottom", "left", "right"):
        el = box.find(qn(f"w:{side}"))
        if el is None:
            continue
        val = (el.get(qn("w:val")) or "single").lower()
        if val in ("nil", "none"):
            continue
        try:
            width = max(0.25, min(6.0, int(el.get(qn("w:sz")) or 4) / 8))
            space = max(0, min(24, int(el.get(qn("w:space")) or 0)))
        except ValueError:
            continue
        color = el.get(qn("w:color")) or ""
        color = f"#{color}" if HEX.match(color) else "#555555"
        style = BORDER_STYLES.get(val, "solid")
        css.append(f"border-{side}:{width:g}pt {style} {color}")
        css.append(f"padding-{side}:{space}pt")
    return css


def _render_paragraph(paragraph, pattern):
    css = _border_css(paragraph)
    align = paragraph.alignment
    if align is None:
        align = _from_style(paragraph.style, lambda s: s.paragraph_format.alignment)
    if align in ALIGN:
        css.append(f"text-align:{ALIGN[align]}")
    fmt = paragraph.paragraph_format
    for attr, prop in (("space_before", "margin-top"), ("space_after", "margin-bottom")):
        value = getattr(fmt, attr)
        if value is not None:
            css.append(f"{prop}:{max(0.0, min(48.0, float(value.pt))):g}pt")
    indent = fmt.left_indent
    bullet = _is_bullet(paragraph)
    if indent is not None:
        css.append(f"margin-left:{max(0.0, min(120.0, float(indent.pt))):g}pt")
    elif bullet:
        css.append("margin-left:1.4em")
    if fmt.right_indent is not None:
        css.append(f"margin-right:{max(0.0, min(120.0, float(fmt.right_indent.pt))):g}pt")
    if fmt.first_line_indent is not None:
        css.append(f"text-indent:{max(-120.0, min(120.0, float(fmt.first_line_indent.pt))):g}pt")
    spacing = fmt.line_spacing
    if isinstance(spacing, float) and 0.8 <= spacing <= 3.0:
        css.append(f"line-height:{spacing:g}")

    parts = []
    for item in paragraph.iter_inner_content():
        runs = [item] if isinstance(item, Run) else item.runs if isinstance(item, Hyperlink) else []
        for run in runs:
            parts.append(_render_run(run, paragraph, pattern))
    body = "".join(parts)
    if not body.strip() and not paragraph.text.strip():
        return '<div class="rp-blank"></div>'
    if bullet:
        body = "&bull;&nbsp;" + body
    style_attr = f' style="{";".join(css)}"' if css else ""
    return f'<div class="rp-p"{style_attr}>{body}</div>'


def _render_table(table):
    rows = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if id(cell._tc) in seen:
                continue
            seen.add(id(cell._tc))
            inner = "".join(_render_paragraph(p, None) for p in cell.paragraphs)
            cells.append(f"<td>{inner}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<table class="rp-table">' + "".join(rows) + "</table>"


def _open(file):
    try:
        if hasattr(file, "seek"):
            file.seek(0)
        return docx.Document(file)
    except Exception as exc:
        raise PreviewError("This file could not be opened as a Word document.") from exc


def has_positioned_text(file) -> bool:
    """True if the file uses floating frames or text boxes (common in templates and
    files converted from PDF). The quick preview cannot place these."""
    document = _open(file)
    body = document.element.body
    return bool(body.xpath(".//w:framePr") or body.xpath(".//w:txbxContent"))


def render_docx_html(file, highlight_skills=(), baseline_file=None) -> str:
    """Approximate HTML for a DOCX. Every piece of text is escaped.

    Added skills are highlighted only in paragraphs that do not exist in the baseline.
    """
    document = _open(file)
    pattern = _skill_pattern(highlight_skills)
    unseen = None
    if baseline_file is not None and pattern is not None:
        try:
            unseen = Counter(p.text for p in _open(baseline_file).paragraphs)
        except PreviewError:
            unseen = None

    out, count = [], 0
    for child in document.element.body.iterchildren():
        if count >= MAX_BLOCKS:
            break
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, document)
            use = None
            if unseen is not None:
                if unseen[paragraph.text] > 0:
                    unseen[paragraph.text] -= 1
                else:
                    use = pattern
            out.append(_render_paragraph(paragraph, use))
            count += 1
        elif child.tag == qn("w:tbl"):
            out.append(_render_table(Table(child, document)))
            count += 1
    return "\n".join(out)