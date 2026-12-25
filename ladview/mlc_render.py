"""A renderer that follows the MLCEdit 2.37.0 ladder-view appearance.

The geometry and drawing conventions below were read from the installed
MLCEdit.exe:

* 60 x 50 pixel cells, 10 cells (600 px) per ladder area, 34 px row-number
  gutter.
* 2 px black power rails and wires, white background, no grid.
* NSimSun 10 pt for cell text and row numbers.
* Contact / coil / function symbols are the original 1000-series resource
  bitmaps from MLCEdit's Resources directory (copied here as transparent
  PNGs).
* Operand text at (x + 7, y + 36); short device comments at (x + 2, y + 2);
  function title at (x + 10, y + 6); operands at (x + 57, y + 4 / y + 18);
  row comments at (x + 5, y + 18) as {comment}.

Differences that are intentional:

* The vertical grid is hidden by default, matching MLCEdit.
* Row numbers are displayed 1-based, like MLCEdit.
* The model used here is the V12 layout returned by plctool, so its logical
  columns can be wider than the original V10 10-column grid. The drawing
  style, symbols, fonts and metrics are MLCEdit's.
"""

from __future__ import annotations

import base64
import math
from html import escape
from pathlib import Path
from xml.sax.saxutils import quoteattr

from .model import Comment, LdObject, Project, Section
from .render import SectionLayout, SvgLayout

COL_W = 60.0
ROW_H = 50.0
DEFAULT_WIRE_DROP = 0.0
GUTTER = 34.0
MARGIN_RIGHT = 4.0
TOP_PAD = 4.0
SECTION_HEADER_H = 28.0
SECTION_GAP = 6.0
ROW_BASE = 1

ASSET_DIR = Path(__file__).resolve().parent / "assets" / "mlcedit"

_IMAGE_CODES = ("1000", "1021", "1022", "1023", "1024", "1025", "1026", "1027",
                "1028", "1029", "1030", "1031", "1032", "1033")
_IMAGE_URI_CACHE: dict[str, str] = {}


def _image_uri(code: str) -> str:
    if code in _IMAGE_URI_CACHE:
        return _IMAGE_URI_CACHE[code]
    path = ASSET_DIR / f"{code}.png"
    if not path.is_file():
        raise FileNotFoundError("MLCEdit symbol bitmap missing: " + str(path))
    uri = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    _IMAGE_URI_CACHE[code] = uri
    return uri


def _image_defs() -> str:
    bits = ['<defs>']
    for code in _IMAGE_CODES:
        bits.append(
            f'<image id="mlc-{code}" x="0" y="0" width="60" height="50" '
            f'href="{_image_uri(code)}" />'
        )
    bits.append("</defs>")
    return "\n".join(bits)


STYLE = """
svg { background: #ffffff; }
.mlc-wire { fill: none; stroke: #000000; stroke-width: 2; stroke-linecap: square; stroke-linejoin: miter; }
.mlc-wire.add { stroke: #16a34a; }
.mlc-wire.del { stroke: #dc2626; }
.mlc-wire.mod { stroke: #d97706; }
.mlc-wire-highlight { stroke-width: 2.4; opacity: 0.95; }
.mlc-wire-halo { fill: none; stroke: #f59e0b; stroke-width: 5.5; opacity: 0.28; stroke-linecap: round; stroke-linejoin: round; }
.mlc-block-bg { fill: #ffffff; }
.mlc-rail { fill: none; stroke: #000000; stroke-width: 2;  pointer-events: none; }
.mlc-label { font-family: NSimSun, SimSun, "Microsoft YaHei", monospace; font-size: 13.33px; fill: #000000; }
.mlc-comment { font-family: NSimSun, SimSun, "Microsoft YaHei", monospace; font-size: 13.33px; fill: #000000; }
.mlc-rownum { font-family: NSimSun, SimSun, "Microsoft YaHei", monospace; font-size: 13.33px; fill: #000000; }
.mlc-rownum.add { fill: #15803d; }
.mlc-rownum.del { fill: #b91c1c; }
.mlc-rownum.mod { fill: #b45309; }
.mlc-func-title { font-family: NSimSun, SimSun, "Microsoft YaHei", monospace; font-size: 13.33px; fill: #000000; }
.mlc-func-op { font-family: NSimSun, SimSun, "Microsoft YaHei", monospace; font-size: 13.33px; fill: #000000; }
.mlc-header { fill: #f0f0f0; stroke: #808080; stroke-width: 1; }
.mlc-header.add { fill: #e7f7e9; stroke: #16a34a; }
.mlc-header.del { fill: #fde8e8; stroke: #dc2626; }
.mlc-header-title { font-family: "Microsoft Sans Serif", Tahoma, sans-serif; font-size: 12px; font-weight: bold; fill: #000000; }
.mlc-header-meta { font-family: "Microsoft Sans Serif", Tahoma, sans-serif; font-size: 11px; text-anchor: end; fill: #333333; }
.mlc-band.add { fill: #f2fbf4; }
.mlc-band.del { fill: #fef4f4; }
.mlc-band.mod { fill: #fffaf2; }
.mlc-outline { fill: none; stroke-width: 1.2; stroke-dasharray: 3 2; }
.mlc-outline.add { stroke: #16a34a; }
.mlc-outline.del { stroke: #dc2626; }
.mlc-outline.mod { stroke: #f59e0b; }
.mlc-cell-bg.add { fill: #eefaf0; }
.mlc-cell-bg.del { fill: #fff1f1; }
.mlc-cell-bg.mod { fill: #fff1d6; }
.mlc-cell-hit, .mlc-comment-hit, .mlc-row-hit { fill: transparent; pointer-events: all; }
.mlc-filler { fill: #e5e7eb; }
.mlc-cell.mod .mlc-label, .mlc-cell.mod .mlc-func-title, .mlc-cell.mod .mlc-func-op { fill: #b45309; }
.mlc-cell.pending .mlc-outline, .mlc-cell.pending .mlc-cell-bg { stroke: #2563eb; outline: none; }
.mlc-cell.pending .mlc-cell-bg { fill: #eff6ff; }
.mlc-change-mark { fill: #d97706; }
"""

FUNCTION_TITLE_MAP = {
    "EQ": "CMP =",
    "LT": "CMP <",
    "GT": "CMP >",
    "MOV": "MOV",
    "ADD2": "ADD",
    "SUB2": "SUB",
    "MUL2": "MUL",
    "DIV2": "DIV",
    "PLCAXRUN": "AX  RUN",
    "AXRUN": "AX  RUN",
    "PLCAXSTOP": "AX  STOP",
    "AXSTOP": "AX  STOP",
    "PLCAXMOVE": "AX  MOVE",
    "AXMOVE": "AX  MOVE",
    "BGNDRUN": "BGnd Run",
    "BGNDSTOP": "BGnd Stop",
    "TIM_1ms": "TIM .001 sec",
    "TIM_10ms": "TIM .01 sec",
    "TIM_100ms": "TIM .1 sec",
    "TIM_1000ms": "TIM 1 sec",
    "TIM_1MS": "TIM .001 sec",
    "TIM_10MS": "TIM .01 sec",
    "TIM_100MS": "TIM .1 sec",
    "TIM_1000MS": "TIM 1 sec",
}


def _function_title(obj: LdObject) -> str:
    return FUNCTION_TITLE_MAP.get(obj.type_name, obj.type_name or obj.kind)


def _operands(obj: LdObject) -> list[str]:
    """Return the two operand strings in the style of MLCEdit's function cell."""
    ins = [v.identifier for v in obj.variables if v.scope == "IN" and v.identifier]
    outs = [v.identifier for v in obj.variables if v.scope == "OUT" and v.identifier]
    inouts = [v.identifier for v in obj.variables if v.scope == "INOUT" and v.identifier]
    name = (obj.type_name or "").upper()
    if name.startswith("TIM_") or name.startswith("CNT"):
        order = inouts + ins + outs
    elif name in ("MOV", "MOV_R"):
        order = ins + outs + inouts
    elif name in ("ADD2", "SUB2", "MUL2", "DIV2", "ADD", "SUB", "MUL", "DIV"):
        order = ins + inouts + outs
    elif name in ("EQ", "LT", "GT", "EQ_R", "LT_R", "GT_R"):
        order = ins + inouts + outs
    else:
        order = ins + inouts + outs
    seen = []
    for item in order:
        if item not in seen:
            seen.append(item)
    return seen[:2]


def _comment_text(text: str) -> str:
    if not text:
        return ""
    # MLCEdit draws comment cells as {comment}. The V10 data may already carry
    # the braces; avoid doubling them.
    if text.startswith("{") and text.endswith("}"):
        return text
    return "{" + text + "}"


def _fmt(value: float) -> str:
    s = f"{value:.3f}".rstrip("0").rstrip(".")
    return s if s else "0"


def _approx_text_width(text: str) -> float:
    return sum(13.2 if ord(ch) > 127 else 7.6 for ch in text)


def _fit_text(text: str, max_width: float | None = None, max_chars: int | None = None) -> str:
    if not text:
        return text
    fits_width = max_width is None or _approx_text_width(text) <= max_width
    fits_chars = max_chars is None or len(text) <= max_chars
    if fits_width and fits_chars:
        return text
    ellipsis = "…"
    out = ""
    for ch in text:
        candidate = out + ch
        if max_width is not None and _approx_text_width(candidate + ellipsis) > max_width:
            break
        if max_chars is not None and len(candidate) + 1 > max_chars:
            break
        out = candidate
    return (out + ellipsis) if out else ellipsis


class MlcSvgRenderer:
    def __init__(self, project: Project, diff=None, side: str | None = None, show_grid: bool = False,
                 wire_drop: float = DEFAULT_WIRE_DROP):
        self.project = project
        self.diff = diff
        self.side = side
        self.show_grid = show_grid
        self.wire_drop = wire_drop
        self.parts: list[str] = []
        self.layout = SvgLayout(0, 0, {})

        self.global_left = 0.0
        self.global_right = 12.0
        xs = []
        for sec in project.sections:
            xs.append(sec.left_rail_x)
            xs.append(sec.right_rail_x)
            xs.extend(o.x + max(o.width, 1.0 if o.kind in ("Contact", "Coil") else 0.0) for o in sec.objects)
        if xs:
            self.global_left = min(xs)
            self.global_right = max(xs)
        if self.global_right <= self.global_left:
            self.global_right = self.global_left + 10.0

    # ---- diff helpers -------------------------------------------------
    def _section_status(self, sec: Section):
        if self.diff is None:
            return None
        fn = getattr(self.diff, "section_status", None)
        return fn(self.side, sec.key) if fn is not None else None

    def _section_has_changes(self, sec: Section) -> bool:
        if self.diff is None:
            return False
        fn = getattr(self.diff, "section_has_changes", None)
        return bool(fn(self.side, sec.key)) if fn is not None else False

    def _row_status(self, sec: Section, y: float):
        st = self._section_status(sec)
        if st:
            return st
        if self.diff is None:
            return None
        fn = getattr(self.diff, "row_status", None)
        return fn(self.side, sec.key, y) if fn is not None else None

    def _object_status(self, sec: Section, obj: LdObject):
        st = self._section_status(sec)
        if st:
            return st
        if self.diff is None:
            return None
        fn = getattr(self.diff, "object_status", None)
        return fn(self.side, sec.key, obj.uid) if fn is not None else None

    def _wire_status(self, sec: Section, target: LdObject, conn):
        st = self._section_status(sec)
        if st:
            return st
        if self.diff is None:
            return None
        fn = getattr(self.diff, "wire_status", None)
        if fn is not None:
            st = fn(self.side, sec.key, target.uid, conn)
            if st:
                return st
        st = self._object_status(sec, target)
        if st:
            return st
        if conn.source is not None:
            st = self._object_status(sec, conn.source)
            if st:
                return st
        return None

    # ---- coordinates --------------------------------------------------
    def _sx(self, x: float) -> float:
        return GUTTER + (x - self.global_left) * COL_W

    def _sy(self, sl: SectionLayout, y: float) -> float:
        return sl.rows_top + (y - sl.min_y) * ROW_H

    def _section_width(self) -> float:
        return GUTTER + (self.global_right - self.global_left) * COL_W + MARGIN_RIGHT

    # ---- render -------------------------------------------------------
    def render(self):
        width = self._section_width()
        y_cursor = TOP_PAD
        for sec in self.project.sections:
            header_top = y_cursor
            rows_top = header_top + SECTION_HEADER_H + 2
            sl = SectionLayout(
                key=sec.key,
                header_top=header_top,
                rows_top=rows_top,
                rows=sec.rows,
                min_y=sec.min_y,
                max_y=sec.max_y,
                row_h=ROW_H,
            )
            self.layout.sections[sec.key] = sl
            y_cursor = rows_top + sec.rows * ROW_H + SECTION_GAP
        self.layout.width = width
        self.layout.height = max(1.0, y_cursor + 2)

        for sec in self.project.sections:
            self._render_section(sec, self.layout.sections[sec.key])

        body = "\n".join(self.parts)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{_fmt(width)}" height="{_fmt(self.layout.height)}" '
            f'viewBox="0 0 {_fmt(width)} {_fmt(self.layout.height)}" '
            f'role="img" aria-label="PLC ladder diagram (MLCEdit style)" '
            f'class="ladder-svg mlcedit-svg">\n'
            f"<style>{STYLE}</style>\n"
            f"{_image_defs()}\n"
            f"{body}\n</svg>"
        )
        return svg, self.layout

    def _append(self, value: str) -> None:
        self.parts.append(value)

    def _render_section(self, sec: Section, sl: SectionLayout) -> None:
        sec_st = self._section_status(sec)
        sec_changed = self._section_has_changes(sec)
        rows = sl.rows
        rows_top = sl.rows_top
        rows_bottom = rows_top + rows * ROW_H

        self._append(f'<g class="mlc-section" data-section={quoteattr(sec.key)}>')

        # Classic caption band. MLCEdit selects programs with tabs; this band
        # is the equivalent tab strip for a read-only viewer.
        head_cls = "mlc-header" + (f" {sec_st}" if sec_st else "")
        self._append(
            f'<rect class="{head_cls}" x="0" y="{_fmt(sl.header_top)}" '
            f'width="{_fmt(self.layout.width)}" height="{_fmt(SECTION_HEADER_H)}" />'
        )
        self._append(
            f'<text class="mlc-header-title" x="7" y="{_fmt(sl.header_top + 19)}">'
            f'{escape(sec.title)}</text>'
        )
        meta = (
            f"{len(sec.objects)} objects · {len(sec.comments)} comments · "
            f"rows {int(round(sec.min_y)) + ROW_BASE}–{int(round(sec.max_y)) + ROW_BASE}"
        )
        if sec_changed and not sec_st:
            meta += " · changed"
        self._append(
            f'<text class="mlc-header-meta" x="{_fmt(self.layout.width - 9)}" '
            f'y="{_fmt(sl.header_top + 19)}">{escape(meta)}</text>'
        )
        if sec_changed and not sec_st:
            self._append(
                f'<circle class="mlc-change-mark" cx="4" cy="{_fmt(sl.header_top + SECTION_HEADER_H / 2)}" r="2.2" />'
            )

        # Changed-row bands. Normal rows are plain white, like MLCEdit.
        for i in range(rows):
            y = sec.min_y + i
            st = self._row_status(sec, y)
            if not st:
                continue
            top = rows_top + i * ROW_H
            self._append(
                f'<rect class="mlc-band {st}" x="{_fmt(GUTTER)}" y="{_fmt(top)}" '
                f'width="{_fmt(self.layout.width - GUTTER - MARGIN_RIGHT)}" height="{_fmt(ROW_H)}" />'
            )

        # Wires. The bitmap cells carry their own stubs; these paths add the
        # connecting wire between cells.
        self._render_wires(sec, sl)

        # Objects (bitmap symbols + text).
        for obj in sec.objects:
            if obj.kind in ("LeftPowerRail", "RightPowerRail"):
                continue
            self._render_object(sec, sl, obj)

        # Row comments.
        for c in sec.comments:
            self._render_comment(sec, sl, c)

        # Power rails are drawn after cells in MLCEdit's Redraw(), so keep the
        # same z-order.
        lx = self._sx(sec.left_rail_x) + 1
        rx = self._sx(sec.right_rail_x) - 1
        self._append(
            f'<path class="mlc-rail" d="M {_fmt(lx)},{_fmt(rows_top)} V {_fmt(rows_bottom)}" />'
        )
        if abs(rx - lx) > 0.1:
            self._append(
                f'<path class="mlc-rail" d="M {_fmt(rx)},{_fmt(rows_top)} V {_fmt(rows_bottom)}" />'
            )

        # Row numbers in the 34 px gutter.
        for i in range(rows):
            y = sec.min_y + i
            top = rows_top + i * ROW_H
            st = self._row_status(sec, y)
            cls = "mlc-rownum" + (f" {st}" if st else "")
            self._append(
                f'<text class="{cls}" x="3" y="{_fmt(top + 30.5)}">{int(round(y)) + ROW_BASE}</text>'
            )

        # Make modified connections visible even when their original y is behind
        # symbols/labels: keep the real black wire, add an orange copy lower down.
        self._render_wire_highlights(sec, sl)

        self._append("</g>")

    def _render_wires(self, sec: Section, sl: SectionLayout) -> None:
        for target in sec.objects:
            if target.kind in ("LeftPowerRail", "RightPowerRail"):
                continue
            for conn in target.connections:
                if len(conn.path) < 2:
                    continue
                st = self._wire_status(sec, target, conn)
                base_st = "" if st == "mod" else st
                cls = "mlc-wire" + (f" {base_st}" if base_st else "")
                pts = [(self._sx(x), self._sy(sl, y)) for x, y in conn.path]
                d = "M " + " L ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
                self._append(f'<path class="{cls}" d="{d}" />')

    def _render_wire_highlights(self, sec: Section, sl: SectionLayout) -> None:
        """Draw modified connections on a lower lane, after labels and symbols."""
        if self.diff is None:
            return
        for target in sec.objects:
            if target.kind in ("LeftPowerRail", "RightPowerRail"):
                continue
            for conn in target.connections:
                if len(conn.path) < 2:
                    continue
                if self._wire_status(sec, target, conn) != "mod":
                    continue
                pts = [(self._sx(x), self._sy(sl, y) + self.wire_drop) for x, y in conn.path]
                d = "M " + " L ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
                self._append(f'<path class="mlc-wire-halo" d="{d}" />')
                self._append(f'<path class="mlc-wire mod mlc-wire-highlight" d="{d}" />')

    def _text_node(self, cls: str, x: float, y: float, text: str, *, full: str | None = None,
                   max_width: float | None = None, max_chars: int | None = None) -> None:
        shown = _fit_text(text, max_width=max_width, max_chars=max_chars)
        full = text if full is None else full
        if shown != text:
            self._append(
                f'<g><title>{escape(full)}</title><text class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}">'
                f'{escape(shown)}</text></g>'
            )
        else:
            self._append(f'<text class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}">{escape(shown)}</text>')

    def _render_object(self, sec: Section, sl: SectionLayout, obj: LdObject) -> None:
        sx = self._sx(obj.x)
        top = self._sy(sl, obj.y)
        st = self._object_status(sec, obj)
        cls = "mlc-object" + (f" {st}" if st else "")
        self._append(f'<g class="{cls}" data-uid="{obj.uid}">')
        self._append(f'<title>{escape(obj.tooltip())}</title>')

        if obj.kind == "LDBlock":
            self._append(
                f'<rect class="mlc-block-bg" x="{_fmt(sx)}" y="{_fmt(top + 2)}" '
                f'width="{_fmt(2 * COL_W)}" height="{_fmt(ROW_H - 4)}" />'
            )

        if obj.kind == "Contact":
            image = "1022" if obj.negated else "1021"
            self._use(image, sx, top)
        elif obj.kind == "Coil":
            if obj.edge == "rising":
                image = "1029"
            elif obj.edge == "falling":
                image = "1030"
            else:
                image = "1027"
            self._use(image, sx, top)
        elif obj.kind == "LDBlock":
            width = max(2.0, obj.width)
            self._use("1023", sx, top)
            self._use("1024", sx + COL_W, top)
        else:
            self._use("1024", sx, top)

        if st:
            width = min(2.0, obj.width) if obj.kind == "LDBlock" else 1.0
            width = max(width, 1.0)
            self._append(
                f'<rect class="mlc-outline {st}" x="{_fmt(sx + 1)}" y="{_fmt(top + 1)}" '
                f'width="{_fmt(width * COL_W - 2)}" height="{_fmt(ROW_H - 2)}" />'
            )

        if obj.kind in ("Contact", "Coil"):
            label = obj.operand or "?"
            self._text_node("mlc-label", sx + 7, top + 46.5, label, max_width=COL_W - 11)
            if obj.device_comment:
                self._text_node("mlc-label", sx + 2, top + 12.5, obj.device_comment,
                                max_width=COL_W - 6)
        elif obj.kind == "LDBlock":
            width = max(2.0, obj.width)
            title_words = _function_title(obj).split() or [_function_title(obj)]
            for line_no, word in enumerate(title_words):
                # Mirror MLCEdit's DrawFuncCellName: break the function name at
                # spaces and draw each word on the next 13px line in the left box.
                self._text_node(
                    "mlc-func-title", sx + 10,
                    top + 16.5 + 13.0 * line_no,
                    word, max_width=COL_W - 14,
                )
            for idx, operand in enumerate(_operands(obj)):
                self._text_node(
                    "mlc-func-op", sx + 57,
                    top + (14.5 if idx == 0 else 28.5),
                    operand,
                    max_width=width * COL_W - 61,
                )
        self._append("</g>")

    def _render_comment(self, sec: Section, sl: SectionLayout, c: Comment) -> None:
        text = _comment_text(c.text or c.text_id or "")
        if not text:
            return
        top = self._sy(sl, c.y)
        st = self._row_status(sec, c.y)
        cls = "mlc-comment" + (f" {st}" if st else "")
        x = self._sx(sec.left_rail_x) + 5
        self._text_node(cls, x, top + 28.5, text, max_width=360, max_chars=20)

    def _use(self, image_code: str, x: float, y: float) -> None:
        self._append(f'<use href="#mlc-{image_code}" x="{_fmt(x)}" y="{_fmt(y)}" />')


def render_project_mlcedit(project: Project, diff=None, side: str | None = None,
                          show_grid: bool = False, wire_drop: float = DEFAULT_WIRE_DROP):
    return MlcSvgRenderer(project, diff=diff, side=side, show_grid=show_grid,
                          wire_drop=wire_drop).render()
