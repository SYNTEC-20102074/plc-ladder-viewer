"""Render the ladder model as a self-contained SVG."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import quoteattr

from .model import Comment, Connection, LdObject, Project, Section

# Drawing constants. These are deliberately compact so a long program remains
# scrollable and side-by-side comparison still fits on a normal monitor.
COL_W = 64.0
ROW_H = 36.0
MARGIN_LEFT = 54.0
MARGIN_RIGHT = 28.0
SECTION_HEADER_H = 34.0
SECTION_GAP = 18.0
TOP_PAD = 6.0

FONT = "Segoe UI, Microsoft YaHei, Noto Sans CJK SC, sans-serif"
MONO = "Consolas, Cascadia Mono, monospace"


@dataclass
class SectionLayout:
    key: str
    header_top: float
    rows_top: float
    rows: int
    min_y: float
    max_y: float
    row_h: float


@dataclass
class SvgLayout:
    width: float
    height: float
    sections: Dict[str, SectionLayout]


STYLE = f"""
svg {{ background: #ffffff; font-family: {FONT}; }}
.rail {{ stroke: #64748b; stroke-width: 2.2; fill: none; }}
.wire {{ fill: none; stroke: #475569; stroke-width: 1.45; stroke-linecap: round; stroke-linejoin: round; }}
.wire.add {{ stroke: #16a34a; }}
.wire.del {{ stroke: #dc2626; }}
.wire.mod {{ stroke: #d97706; }}
.junction {{ fill: #475569; }}
.grid {{ stroke: #eef2f7; stroke-width: 0.8; stroke-dasharray: 2 7; fill: none; }}
.rowband {{ fill: #ffffff; }}
.rowband.alt {{ fill: #fafcff; }}
.rowband.add {{ fill: #dcfce7; }}
.rowband.del {{ fill: #fee2e2; }}
.rowband.mod {{ fill: #fef3c7; }}
.section-head {{ fill: #1e293b; }}
.section-head.add {{ fill: #16a34a; }}
.section-head.del {{ fill: #dc2626; }}
.section-title {{ fill: #f8fafc; font-size: 12px; font-weight: 600; }}
.section-meta {{ fill: #cbd5e1; font-size: 10px; text-anchor: end; }}
.section-mark {{ fill: #f59e0b; }}
.obj .sym {{ stroke: #0f172a; stroke-width: 1.6; fill: none; stroke-linejoin: round; stroke-linecap: round; }}
.obj .label {{ fill: #0f172a; font-size: 9.5px; text-anchor: middle; }}
.obj .block {{ fill: #ffffff; stroke: #334155; stroke-width: 1.25; }}
.obj .block-title {{ fill: #0f172a; font-size: 9.6px; font-weight: 600; text-anchor: middle; }}
.obj .block-args {{ fill: #64748b; font-size: 7.8px; text-anchor: middle; }}
.obj.add .sym, .obj.add .block {{ stroke: #16a34a; }}
.obj.add .block {{ fill: #f0fdf4; }}
.obj.add .label, .obj.add .block-title {{ fill: #166534; }}
.obj.del .sym, .obj.del .block {{ stroke: #dc2626; }}
.obj.del .block {{ fill: #fef2f2; }}
.obj.del .label, .obj.del .block-title {{ fill: #991b1b; }}
.obj.mod .sym, .obj.mod .block {{ stroke: #d97706; }}
.obj.mod .block {{ fill: #fffbeb; }}
.obj.mod .label, .obj.mod .block-title {{ fill: #92400e; }}
.rowlabel {{ fill: #94a3b8; font-size: 8px; text-anchor: end; font-family: {MONO}; }}
.rowlabel.add {{ fill: #15803d; font-weight: 600; }}
.rowlabel.del {{ fill: #b91c1c; font-weight: 600; }}
.rowlabel.mod {{ fill: #b45309; font-weight: 600; }}
.comment-band {{ fill: #f8fafc; }}
.comment-accent {{ fill: #cbd5e1; }}
.comment-text {{ fill: #64748b; font-size: 10.2px; }}
.comment.add .comment-text {{ fill: #166534; }}
.comment.del .comment-text {{ fill: #991b1b; }}
.comment.mod .comment-text {{ fill: #92400e; }}
.grid-toggle-off .grid {{ display: none; }}
"""


def _fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return s if s else "0"


def _text(x: float, y: float, text: str, cls: str = "", extra: str = "") -> str:
    if text is None:
        text = ""
    attrs = f' class="{cls}"' if cls else ""
    if extra:
        attrs += " " + extra
    return f'<text x="{_fmt(x)}" y="{_fmt(y)}"{attrs}>{escape(str(text))}</text>'


class SvgRenderer:
    def __init__(self, project: Project, diff=None, side: Optional[str] = None, show_grid: bool = True):
        self.project = project
        self.diff = diff
        self.side = side
        self.show_grid = show_grid
        self.parts: List[str] = []
        self.layout = SvgLayout(0, 0, {})
        self._statuses: Dict[int, str] = {}

        self.global_left = 0.0
        self.global_right = 12.0
        xs = []
        for sec in project.sections:
            xs.append(sec.left_rail_x)
            xs.append(sec.right_rail_x)
            xs.extend(o.x + o.width for o in sec.objects)
        if xs:
            self.global_left = min(xs)
            self.global_right = max(xs)
        if self.global_right <= self.global_left:
            self.global_right = self.global_left + 12.0

    # ---- diff helpers -------------------------------------------------
    def _section_status(self, sec: Section) -> Optional[str]:
        if self.diff is None:
            return None
        fn = getattr(self.diff, "section_status", None)
        if fn is not None:
            return fn(self.side, sec.key)
        # A sensible fallback: any coloured row inside the section.
        try:
            for y in range(int(sec.min_y), int(sec.max_y) + 1):
                st = self._row_status(sec, y)
                if st:
                    return st
        except Exception:
            pass
        return None

    def _section_has_changes(self, sec: Section) -> bool:
        if self.diff is None:
            return False
        fn = getattr(self.diff, "section_has_changes", None)
        if fn is not None:
            return bool(fn(self.side, sec.key))
        return self._section_status(sec) is not None

    def _row_status(self, sec: Section, y: float) -> Optional[str]:
        sec_st = self._section_status(sec)
        if sec_st:
            return sec_st
        if self.diff is None:
            return None
        fn = getattr(self.diff, "row_status", None)
        if fn is not None:
            return fn(self.side, sec.key, y)
        return None

    def _object_status(self, sec: Section, obj: LdObject, y: float) -> Optional[str]:
        if self.diff is None:
            return None
        st = self._section_status(sec)
        if st:
            return st
        fn = getattr(self.diff, "object_status", None)
        if fn is not None:
            return fn(self.side, sec.key, obj.uid)
        return None

    # ---- coordinate helpers ------------------------------------------
    def _sx(self, x: float) -> float:
        return MARGIN_LEFT + (x - self.global_left) * COL_W

    def _sy(self, sec_layout: SectionLayout, y: float) -> float:
        return sec_layout.rows_top + (y - sec_layout.min_y) * ROW_H

    def _section_width(self) -> float:
        return MARGIN_LEFT + (self.global_right - self.global_left) * COL_W + MARGIN_RIGHT

    # ---- render -------------------------------------------------------
    def render(self) -> Tuple[str, SvgLayout]:
        width = self._section_width()
        y_cursor = TOP_PAD
        for sec in self.project.sections:
            rows = sec.rows
            header_top = y_cursor
            rows_top = header_top + SECTION_HEADER_H
            sec_layout = SectionLayout(
                key=sec.key,
                header_top=header_top,
                rows_top=rows_top,
                rows=rows,
                min_y=sec.min_y,
                max_y=sec.max_y,
                row_h=ROW_H,
            )
            self.layout.sections[sec.key] = sec_layout
            y_cursor = rows_top + rows * ROW_H + SECTION_GAP

        self.layout.width = width
        self.layout.height = max(1.0, y_cursor + 2)

        # One <g> for every section. The order inside matters: row bands,
        # grid, wires, rails, objects, comments, labels.
        for sec in self.project.sections:
            self._render_section(sec, self.layout.sections[sec.key])

        body = "\n".join(self.parts)
        if not self.show_grid:
            # UI layer can hide the grid via CSS; kept in markup for toggling.
            pass
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{_fmt(width)}" height="{_fmt(self.layout.height)}" '
            f'viewBox="0 0 {_fmt(width)} {_fmt(self.layout.height)}" '
            f'role="img" aria-label="PLC ladder diagram" class="ladder-svg">\n'
            f"<style>{STYLE}</style>\n"
            f"{body}\n</svg>"
        )
        return svg, self.layout

    def _append(self, s: str) -> None:
        self.parts.append(s)

    def _render_section(self, sec: Section, sl: SectionLayout) -> None:
        sec_status = self._section_status(sec)
        sec_changed = self._section_has_changes(sec)
        rows = sl.rows
        rows_top = sl.rows_top
        rows_bottom = rows_top + rows * ROW_H

        self._append(f'<g class="section" data-section={quoteattr(sec.key)}>')

        # Section header.
        head_cls = "section-head"
        if sec_status:
            head_cls += " " + sec_status
        self._append(
            f'<rect class="{head_cls}" x="0" y="{_fmt(sl.header_top)}" '
            f'width="{_fmt(self.layout.width)}" height="{_fmt(SECTION_HEADER_H)}" />'
        )
        title = sec.title
        self._append(_text(14, sl.header_top + 22, title, "section-title"))
        meta = f"{len(sec.objects)} objects · {len(sec.comments)} comments · rows {int(round(sec.min_y))}–{int(round(sec.max_y))}"
        if sec_changed and not sec_status:
            meta += " · changed"
        self._append(_text(self.layout.width - 14, sl.header_top + 22, meta, "section-meta"))
        if sec_changed and not sec_status:
            self._append(f'<circle class="section-mark" cx="7" cy="{_fmt(sl.header_top + SECTION_HEADER_H / 2)}" r="2.6" />')

        # Row bands.
        for i in range(rows):
            y = sec.min_y + i
            top = rows_top + i * ROW_H
            st = self._row_status(sec, y)
            cls = "rowband"
            if st:
                cls += " " + st
            elif i % 2 == 1:
                cls += " alt"
            self._append(
                f'<rect class="{cls}" x="0" y="{_fmt(top)}" width="{_fmt(self.layout.width)}" '
                f'height="{_fmt(ROW_H)}" />'
            )

        # Vertical grid at integer relay / cell boundaries.
        if self.show_grid:
            self._append('<g class="grid">')
            gx0 = int(math_floor(self.global_left)) - 1
            gx1 = int(math_ceil(self.global_right)) + 1
            for gx in range(gx0, gx1 + 1):
                xx = self._sx(gx)
                if 0 <= xx <= self.layout.width:
                    self._append(
                        f'<line x1="{_fmt(xx)}" y1="{_fmt(rows_top)}" x2="{_fmt(xx)}" '
                        f'y2="{_fmt(rows_bottom)}" />'
                    )
            self._append("</g>")

        # Wires (behind the rail and components).
        self._render_wires(sec, sl)

        # Rails.
        lx = self._sx(sec.left_rail_x)
        rx = self._sx(sec.right_rail_x)
        self._append(
            f'<path class="rail" d="M {_fmt(lx)},{_fmt(rows_top)} V {_fmt(rows_bottom)}" />'
        )
        if abs(rx - lx) > 0.1:
            self._append(
                f'<path class="rail" d="M {_fmt(rx)},{_fmt(rows_top)} V {_fmt(rows_bottom)}" />'
            )

        # Objects.
        object_ys = set()
        for obj in sec.objects:
            if obj.kind in ("LeftPowerRail", "RightPowerRail"):
                continue
            object_ys.add(int(round(obj.y)))
            self._render_object(sec, sl, obj)

        # Comments.
        comment_ys = set()
        for c in sec.comments:
            comment_ys.add(int(round(c.y)))
            self._render_comment(sec, sl, c)

        # Row labels.
        for i in range(rows):
            y = sec.min_y + i
            top = rows_top + i * ROW_H
            has_content = int(round(y)) in object_ys or int(round(y)) in comment_ys
            if not has_content and int(round(y)) % 10 != 0:
                continue
            st = self._row_status(sec, y)
            cls = "rowlabel"
            if st:
                cls += " " + st
            self._append(_text(lx - 9, top + 23, str(int(round(y))), cls))

        self._append("</g>")

    def _wire_status(self, sec: Section, obj: LdObject, conn: Connection) -> Optional[str]:
        if self.diff is None:
            return None
        sec_st = self._section_status(sec)
        if sec_st:
            return sec_st
        fn = getattr(self.diff, "wire_status", None)
        if fn is not None:
            st = fn(self.side, sec.key, obj.uid, conn)
            if st:
                return st
        st = self._object_status(sec, obj, obj.y)
        if st:
            return st
        if conn.source is not None:
            st = self._object_status(sec, conn.source, conn.source.y)
            if st:
                return st
        return None

    def _render_wires(self, sec: Section, sl: SectionLayout) -> None:
        # Junction-degree counter: vertex -> number of wire segments ending there.
        degrees: Dict[Tuple[float, float], int] = {}

        for target in sec.objects:
            if target.kind in ("LeftPowerRail", "RightPowerRail"):
                continue
            for conn in target.connections:
                if len(conn.path) < 2:
                    continue
                st = self._wire_status(sec, target, conn)
                cls = "wire" + (f" {st}" if st else "")
                # Convert to SVG coordinates. The y of the target and source
                # may differ, but all x/y values in the path are already
                # orthogonal from the parser.
                pts = [(self._sx(x), self._sy(sl, y)) for x, y in conn.path]
                d = "M " + " L ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
                self._append(f'<path class="{cls}" d="{d}" />')
                for a, b in zip(pts, pts[1:]):
                    if (round(a[0], 2), round(a[1], 2)) == (round(b[0], 2), round(b[1], 2)):
                        continue
                    degrees[(round(a[0], 2), round(a[1], 2))] = degrees.get((round(a[0], 2), round(a[1], 2)), 0) + 1
                    degrees[(round(b[0], 2), round(b[1], 2))] = degrees.get((round(b[0], 2), round(b[1], 2)), 0) + 1

        # A source output used by several branches needs a junction dot even
        # though it only appears as the endpoint of each branch.
        source_refs: Dict[str, int] = {}
        for obj in sec.objects:
            for conn in obj.connections:
                source_refs[conn.source_id] = source_refs.get(conn.source_id, 0) + 1
        for obj in sec.objects:
            for out in obj.output_points:
                if source_refs.get(out.id, 0) > 1:
                    key = (round(self._sx(out.x), 2), round(self._sy(sl, out.y), 2))
                    degrees[key] = degrees.get(key, 0) + 1

        for (x, y), deg in sorted(degrees.items()):
            if deg >= 3:
                self._append(f'<circle class="junction" cx="{_fmt(x)}" cy="{_fmt(y)}" r="2.25" />')

    def _render_object(self, sec: Section, sl: SectionLayout, obj: LdObject) -> None:
        sx = self._sx(obj.x)
        top = self._sy(sl, obj.y)
        cy = top + ROW_H / 2.0
        st = self._object_status(sec, obj, obj.y)
        if obj.kind == "Contact":
            self._render_contact(obj, sx, top, cy, st)
        elif obj.kind == "Coil":
            self._render_coil(obj, sx, top, cy, st)
        elif obj.kind == "LDBlock":
            self._render_block(obj, sx, top, st)
        else:
            # Unknown object: draw a small neutral box so it is not silently lost.
            self._render_block(obj, sx, top, st)

    def _render_contact(self, obj: LdObject, sx: float, top: float, cy: float, st: Optional[str]) -> None:
        cx = sx + COL_W / 2
        p1 = sx + COL_W * 0.36
        p2 = sx + COL_W * 0.64
        h = 9.0
        cls = "obj contact" + (f" {st}" if st else "")
        self._append(f'<g class="{cls}" data-uid="{obj.uid}">')
        title = escape(obj.tooltip())
        self._append(f"<title>{title}</title>")
        d = (
            f"M {_fmt(sx)},{_fmt(cy)} H {_fmt(p1)} "
            f"M {_fmt(p2)},{_fmt(cy)} H {_fmt(sx + COL_W)} "
            f"M {_fmt(p1)},{_fmt(cy - h)} V {_fmt(cy + h)} "
            f"M {_fmt(p2)},{_fmt(cy - h)} V {_fmt(cy + h)}"
        )
        self._append(f'<path class="sym" d="{d}" />')
        if obj.negated:
            self._append(
                f'<path class="sym" d="M {_fmt(p1 + 2)},{_fmt(cy + h)} L {_fmt(p2 - 2)},{_fmt(cy - h)}" />'
            )
        label = obj.operand or "?"
        font_size = self._fit_font(label, COL_W * 0.95)
        self._append(
            f'<text class="label" x="{_fmt(cx)}" y="{_fmt(top + 12.4)}" '
            f'style="font-size:{font_size}px">{escape(label)}</text>'
        )
        self._append("</g>")

    def _render_coil(self, obj: LdObject, sx: float, top: float, cy: float, st: Optional[str]) -> None:
        cx = sx + COL_W / 2
        r = 7.5
        cls = "obj coil" + (f" {st}" if st else "")
        self._append(f'<g class="{cls}" data-uid="{obj.uid}">')
        self._append(f"<title>{escape(obj.tooltip())}</title>")
        d = (
            f"M {_fmt(sx)},{_fmt(cy)} H {_fmt(cx - r)} "
            f"M {_fmt(cx - r)},{_fmt(cy - 9)} Q {_fmt(cx - r - 5)},{_fmt(cy)} {_fmt(cx - r)},{_fmt(cy + 9)} "
            f"M {_fmt(cx + r)},{_fmt(cy - 9)} Q {_fmt(cx + r + 5)},{_fmt(cy)} {_fmt(cx + r)},{_fmt(cy + 9)} "
            f"M {_fmt(cx + r)},{_fmt(cy)} H {_fmt(sx + COL_W)}"
        )
        self._append(f'<path class="sym" d="{d}" />')
        label = obj.operand or "?"
        if obj.edge == "rising":
            label = "↑ " + label
        elif obj.edge == "falling":
            label = "↓ " + label
        font_size = self._fit_font(label, COL_W * 1.05)
        self._append(
            f'<text class="label" x="{_fmt(cx)}" y="{_fmt(top + 12.4)}" '
            f'style="font-size:{font_size}px">{escape(label)}</text>'
        )
        self._append("</g>")

    def _render_block(self, obj: LdObject, sx: float, top: float, st: Optional[str]) -> None:
        width_px = max(COL_W * 0.85, obj.width * COL_W)
        bx = sx + 3
        bw = width_px - 6
        by = top + 4
        bh = ROW_H - 8
        cls = "obj instruction" + (f" {st}" if st else "")
        self._append(f'<g class="{cls}" data-uid="{obj.uid}">')
        self._append(f"<title>{escape(obj.tooltip())}</title>")
        self._append(
            f'<rect class="sym block" x="{_fmt(bx)}" y="{_fmt(by)}" width="{_fmt(bw)}" '
            f'height="{_fmt(bh)}" rx="4" />'
        )
        label = obj.type_name or obj.kind
        cx = bx + bw / 2
        summary = obj.block_summary()
        # The first line is always the instruction name. A second, smaller
        # line shows the most useful operands without turning the box into an
        # unreadable paragraph.
        if summary:
            title_y = by + 16
            args_y = by + 27.5
            font_size = self._fit_font(label, bw * 0.94, base=11.0, min_size=7.5)
            self._append(
                f'<text class="block-title" x="{_fmt(cx)}" y="{_fmt(title_y)}" '
                f'style="font-size:{font_size}px">{escape(label)}</text>'
            )
            arg_text = summary
            # Keep to a single line; the full value is available in the tooltip.
            if len(arg_text) > 42:
                arg_text = arg_text[:41] + "…"
            self._append(
                f'<text class="block-args" x="{_fmt(cx)}" y="{_fmt(args_y)}">{escape(arg_text)}</text>'
            )
        else:
            self._append(
                f'<text class="block-title" x="{_fmt(cx)}" y="{_fmt(by + bh / 2 + 3.5)}">'
                f'{escape(label)}</text>'
            )
        self._append("</g>")

    def _render_comment(self, sec: Section, sl: SectionLayout, c: Comment) -> None:
        text = c.text or c.text_id or ""
        if not text:
            return
        top = self._sy(sl, c.y)
        st = self._row_status(sec, c.y)
        cls = "comment" + (f" {st}" if st else "")
        self._append(f'<g class="{cls}" data-comment-uid="{c.uid}">')
        self._append(f"<title>{escape(text)}</title>")
        # Keep the comment marker inside the rails.  A full-width band would
        # paint over the vertical power rails on comment rows.
        accent_x = self._sx(sec.left_rail_x) + 5
        self._append(
            f'<rect class="comment-accent" x="{_fmt(accent_x)}" y="{_fmt(top + 4)}" width="3" '
            f'height="{_fmt(ROW_H - 8)}" />'
        )
        x = accent_x + 8
        font_size = 10.2
        if len(text) > 90:
            font_size = 8.6
        self._append(
            f'<text class="comment-text" x="{_fmt(x)}" y="{_fmt(top + 23)}" '
            f'style="font-size:{font_size}px">{escape(text)}</text>'
        )
        self._append("</g>")

    @staticmethod
    def _fit_font(text: str, max_width: float, base: float = 9.5, min_size: float = 6.8) -> float:
        # Rough text width estimate. CJK glyphs are ~1em, Latin ~0.56em.
        units = 0.0
        for ch in text:
            units += 1.0 if ord(ch) > 0x2E80 else 0.56
        if units <= 0:
            return base
        size = base
        width = units * size
        if width > max_width:
            size = max(min_size, size * max_width / width)
        return round(size, 2)


def math_floor(v: float) -> int:
    import math

    return int(math.floor(v))


def math_ceil(v: float) -> int:
    import math

    return int(math.ceil(v))


def render_project(project: Project, diff=None, side: Optional[str] = None, show_grid: bool = True) -> Tuple[str, SvgLayout]:
    return SvgRenderer(project, diff=diff, side=side, show_grid=show_grid).render()
