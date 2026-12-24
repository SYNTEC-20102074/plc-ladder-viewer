"""Standalone HTML pages for single-view and side-by-side ladder diffs."""

from __future__ import annotations

from html import escape
from typing import Dict, List, Optional, Sequence, Tuple

from .diffing import Change, DiffResult
from .render import SvgLayout


def _fmt(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _layout_y(layout: SvgLayout, section_key: str, kind: str, y: Optional[int]) -> Optional[float]:
    sl = layout.sections.get(section_key)
    if sl is None:
        return None
    if kind == "section":
        return sl.header_top
    if y is None:
        return None
    return sl.rows_top + (y - sl.min_y) * sl.row_h


def _change_y_attrs(change: Change, old_layout: SvgLayout, new_layout: SvgLayout) -> str:
    old_y = _layout_y(old_layout, change.section_key, "section" if change.kind == "section" else "row", change.old_y)
    new_y = _layout_y(new_layout, change.section_key, "section" if change.kind == "section" else "row", change.new_y)
    bits = []
    if old_y is not None:
        bits.append(f'data-old-y="{_fmt(old_y)}"')
    if new_y is not None:
        bits.append(f'data-new-y="{_fmt(new_y)}"')
    return " ".join(bits)


def _change_html(change: Change, idx: int, old_layout: SvgLayout, new_layout: SvgLayout, row_base: int = 0) -> str:
    y_attrs = _change_y_attrs(change, old_layout, new_layout)
    if change.kind == "section":
        label = f"{escape(change.section_title)}<span class=\"tiny\">整个程序段</span>"
    elif change.new_y is not None:
        label = f"{escape(change.section_title)}<span class=\"tiny\">行 {change.new_y + row_base}</span>"
    else:
        label = f"{escape(change.section_title)}<span class=\"tiny\">行 {change.old_y + row_base}</span>"
    details = " · ".join(change.details) if change.details else "changed"
    return (
        f'<button type="button" class="change {change.status}" {y_attrs} '
        f'data-change-index="{idx}">'
        f'<span class="change-head"><span class="change-kind">{_status_cn(change.status)}</span>{label}</span>'
        f'<span class="change-detail">{escape(details)}</span>'
        f'</button>'
    )


def _status_cn(status: str) -> str:
    return {"add": "新增", "del": "删除", "mod": "修改"}.get(status, status)


def _section_list_html(project, layout: SvgLayout, row_base: int = 0) -> str:
    items = []
    for sec in project.sections:
        sl = layout.sections.get(sec.key)
        if sl is None:
            continue
        items.append(
            f'<button type="button" class="change section-link" data-y="{_fmt(sl.header_top)}">'
            f'<span class="change-head"><span class="change-kind">段</span>{escape(sec.title)}</span>'
            f'<span class="change-detail">{len(sec.objects)} 个对象 · 行 {int(round(sec.min_y)) + row_base}–{int(round(sec.max_y)) + row_base}</span>'
            f'</button>'
        )
    return "\n".join(items)


def _warnings_html(warnings: Sequence[dict]) -> str:
    if not warnings:
        return ""
    items = []
    for w in warnings:
        code = w.get("code", "?")
        row = w.get("row", 0)
        col = w.get("column", 0)
        stage = w.get("stage", "")
        msg = w.get("message") or ""
        text = f"{stage + ': ' if stage else ''}{code} row {row}, column {col}"
        if msg:
            text += f" — {msg}"
        items.append(f"<li>{escape(text)}</li>")
    return (
        '<details class="warn"><summary>转换提示（' + str(len(warnings)) + '）</summary>'
        '<ul>' + "".join(items) + '</ul></details>'
    )


MLCEDIT_PAGE_CSS = r"""
body.theme-mlcedit {
  --bg: #f1f5f9;
  --panel: #ffffff;
  --line: #e2e8f0;
  --text: #0f172a;
  --muted: #64748b;
  --add: #16a34a;
  --add-bg: #ecfdf5;
  --del: #dc2626;
  --del-bg: #fef2f2;
  --mod: #d97706;
  --mod-bg: #fffbeb;
  background: #f1f5f9;
  color: #0f172a;
  font-family: "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", Tahoma, sans-serif;
}
body.theme-mlcedit header.top {
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
  padding: 10px 14px;
}
body.theme-mlcedit header.top .title-row { align-items: baseline; }
body.theme-mlcedit h1 {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0;
  color: #0f172a;
}
body.theme-mlcedit .subtitle { color: #64748b; font-size: 11px; }
body.theme-mlcedit .toolbar { margin-top: 6px; gap: 6px; }
body.theme-mlcedit button.tool {
  height: 28px;
  padding: 0 10px;
  border: 1px solid #dbe2ea;
  border-radius: 6px;
  background: #ffffff;
  color: #0f172a;
  box-shadow: none;
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
}
body.theme-mlcedit button.tool:hover,
body.theme-mlcedit button.tool:focus {
  background: #f8fafc;
  border-color: #cbd5e1;
  outline: none;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.12);
}
body.theme-mlcedit button.tool:active { background: #eff6ff; border-color: #93c5fd; }
body.theme-mlcedit .pill {
  border: 1px solid #e2e8f0;
  border-radius: 999px;
  background: #f8fafc;
  color: #475569;
  padding: 3px 9px;
  font-size: 11px;
  font-weight: 500;
}
body.theme-mlcedit .pill.add { background: #ecfdf5; border-color: #a7f3d0; color: #047857; }
body.theme-mlcedit .pill.del { background: #fef2f2; border-color: #fecaca; color: #b91c1c; }
body.theme-mlcedit .pill.mod { background: #fffbeb; border-color: #fde68a; color: #b45309; }
body.theme-mlcedit .check { color: #475569; font-size: 11px; }
body.theme-mlcedit .warn { color: #475569; }
body.theme-mlcedit .sidebar { background: #f8fafc; border-right: 1px solid #e2e8f0; }
body.theme-mlcedit .sidebar-head { border-bottom: 1px solid #e2e8f0; padding: 10px 12px; }
body.theme-mlcedit .sidebar-head h2 { font-size: 13px; font-weight: 600; color: #0f172a; margin-bottom: 6px; }
body.theme-mlcedit .legend { gap: 8px; font-size: 11px; color: #64748b; }
body.theme-mlcedit .change-list { background: transparent; padding: 8px; }
body.theme-mlcedit button.change {
  border: 1px solid #e2e8f0;
  border-left-width: 3px;
  border-radius: 8px;
  margin-bottom: 6px;
  padding: 8px 10px;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
}
body.theme-mlcedit button.change.add { border-left-color: #22c55e; }
body.theme-mlcedit button.change.del { border-left-color: #ef4444; }
body.theme-mlcedit button.change.mod { border-left-color: #f59e0b; }
body.theme-mlcedit button.change:hover { background: #f8fafc; border-color: #cbd5e1; }
body.theme-mlcedit button.change.active {
  background: #eff6ff;
  border-color: #93c5fd;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.12);
}
body.theme-mlcedit .change-head { font-size: 12px; font-weight: 600; color: #0f172a; }
body.theme-mlcedit .change-kind {
  border: 1px solid #e2e8f0;
  border-radius: 4px;
  background: #f8fafc;
  color: #475569;
  padding: 0 5px;
  font-size: 10px;
}
body.theme-mlcedit .change-detail { color: #334155; font-size: 11px; margin-top: 4px; }
body.theme-mlcedit .tiny { color: #64748b; font-size: 10px; }
body.theme-mlcedit .pane { border-right: 1px solid #e2e8f0; }
body.theme-mlcedit .pane-head {
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  padding: 7px 12px;
}
body.theme-mlcedit .pane-title { color: #0f172a; font-size: 12px; font-weight: 600; }
body.theme-mlcedit .pane-file { color: #64748b; font-size: 10px; }
body.theme-mlcedit .viewport { background: #ffffff; padding: 0; }
body.theme-mlcedit .viewport svg { margin: 0; }
body.theme-mlcedit label.grid-check { display: none; }
body.theme-mlcedit .swatch { border-radius: 2px; }
body.theme-mlcedit .summary { gap: 6px; }
body.theme-mlcedit.embedded header.top .title-row { display: none; }
body.theme-mlcedit.embedded header.top { padding: 8px 14px; }
body.theme-mlcedit.embedded header.top .toolbar { margin-top: 0; }
"""


def build_html(
    *,
    title: str,
    subtitle: str,
    svg_old: str,
    svg_new: Optional[str] = None,
    old_label: str = "当前文件",
    new_label: str = "新版本",
    old_layout: Optional[SvgLayout] = None,
    new_layout: Optional[SvgLayout] = None,
    diff: Optional[DiffResult] = None,
    warnings: Sequence[dict] = (),
    old_project=None,
    new_project=None,
    show_sections: bool = False,
    theme: str = "modern",
    embedded: bool = False,
) -> str:
    is_diff = svg_new is not None and diff is not None
    row_base = 1 if theme == "mlcedit" else 0
    theme_css = MLCEDIT_PAGE_CSS if theme == "mlcedit" else ""
    changes_html = ""
    summary = ""
    legend = ""
    sidebar_title = "变更"
    sync_control = ""

    if is_diff and old_layout is not None and new_layout is not None:
        changes_html = "\n".join(
            _change_html(c, i, old_layout, new_layout, row_base) for i, c in enumerate(diff.changes)
        )
        if not changes_html:
            changes_html = '<div class="empty">未发现差异</div>'
        s = diff.stats
        summary = (
            f"<span class=\"pill mod\">修改 {s.modified_rows} 行 / {s.modified_objects} 个对象</span>"
            f"<span class=\"pill add\">新增 {s.added_rows} 行</span>"
            f"<span class=\"pill del\">删除 {s.removed_rows} 行</span>"
        )
        legend = (
            '<span class="legend-item"><i class="swatch add"></i>新增</span>'
            '<span class="legend-item"><i class="swatch del"></i>删除</span>'
            '<span class="legend-item"><i class="swatch mod"></i>修改</span>'
        )
        sync_control = (
            '<label class="check"><input type="checkbox" id="sync" checked> 同步滚动</label>'
        )
    else:
        sidebar_title = "程序段"
        if show_sections and old_project is not None and old_layout is not None:
            changes_html = _section_list_html(old_project, old_layout, row_base)
        else:
            changes_html = ""

    sidebar = ""
    sidebar_control = ""
    if is_diff or (show_sections and old_project is not None):
        sidebar = (
            '<aside class="sidebar">'
            f'<div class="sidebar-head"><h2>{sidebar_title}</h2>'
            + (f'<div class="legend">{legend}</div>' if legend else "")
            + '</div>'
            f'<div class="change-list" id="change-list">{changes_html}</div>'
            '</aside>'
            '<div class="sidebar-resizer" id="sidebar-resizer" title="拖动调整宽度，双击复位"></div>'
        )
        sidebar_control = (
            '<button class="tool" id="toggle-sidebar" type="button" title="折叠/展开变更栏">隐藏变更</button>'
        )

    if is_diff:
        panes = (
            '<section class="pane">'
            '<div class="pane-head"><span class="pane-title">旧版本</span>'
            f'<span class="pane-file">{escape(old_label)}</span></div>'
            f'<div class="viewport" data-side="old">{svg_old}</div>'
            '</section>'
            '<section class="pane">'
            '<div class="pane-head"><span class="pane-title">新版本</span>'
            f'<span class="pane-file">{escape(new_label)}</span></div>'
            f'<div class="viewport" data-side="new">{svg_new}</div>'
            '</section>'
        )
        header_title = title
        header_sub = subtitle
    else:
        panes = (
            '<section class="pane">'
            '<div class="pane-head"><span class="pane-title">当前文件</span>'
            f'<span class="pane-file">{escape(old_label)}</span></div>'
            f'<div class="viewport" data-side="new">{svg_old}</div>'
            '</section>'
        )
        header_title = title
        header_sub = subtitle

    warn_html = _warnings_html(warnings)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(header_title)}</title>
<style>
:root {{
  --bg: #eef2f7;
  --panel: #ffffff;
  --line: #dbe3ee;
  --text: #102033;
  --muted: #64748b;
  --add: #16a34a;
  --add-bg: #dcfce7;
  --del: #dc2626;
  --del-bg: #fee2e2;
  --mod: #d97706;
  --mod-bg: #fef3c7;
  --sidebar-width: 220px;
}}
* {{ box-sizing: border-box; }}
html, body {{ height: 100%; }}
body {{
  margin: 0; background: var(--bg); color: var(--text);
  font-family: "Segoe UI", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
  display: flex; flex-direction: column; overflow: hidden;
}}
header.top {{
  flex: none; background: var(--panel); border-bottom: 1px solid var(--line);
  padding: 10px 16px 10px; box-shadow: 0 1px 2px rgba(15,23,42,.04); z-index: 2;
}}
.title-row {{ display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }}
h1 {{ margin: 0; font-size: 18px; letter-spacing: .2px; }}
.subtitle {{ color: var(--muted); font-size: 12px; }}
.toolbar {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; }}
button.tool, button.change {{
  font: inherit; cursor: pointer; border: 1px solid #cbd5e1; background: #fff; color: #1e293b;
}}
button.tool {{ height: 30px; padding: 0 10px; border-radius: 6px; font-size: 12px; }}
button.tool:hover {{ background: #f8fafc; border-color: #94a3b8; }}
button.tool:active {{ background: #e2e8f0; }}
.summary {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-left: 4px; }}
.pill {{ font-size: 11px; padding: 3px 8px; border-radius: 999px; background: #f1f5f9; color: #334155; }}
.pill.add {{ background: var(--add-bg); color: #166534; }}
.pill.del {{ background: var(--del-bg); color: #991b1b; }}
.pill.mod {{ background: var(--mod-bg); color: #92400e; }}
.check {{ display: flex; align-items: center; gap: 5px; font-size: 12px; color: #334155; }}
.warn {{ margin-top: 7px; font-size: 12px; color: #92400e; }}
.warn summary {{ cursor: pointer; }}
.warn ul {{ margin: 6px 0 0 18px; padding: 0; max-height: 130px; overflow: auto; }}
.warn li {{ margin: 2px 0; }}
main {{ flex: 1; min-height: 0; display: flex; }}
.sidebar {{
  flex: none; width: var(--sidebar-width, 220px); min-width: 150px; background: var(--panel);
  border-right: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0;
}}
.sidebar-resizer {{
  flex: none; width: 6px; cursor: col-resize; background: linear-gradient(to right, transparent 0, transparent 2px, #e2e8f0 2px, #e2e8f0 3px, transparent 3px);
  touch-action: none;
}}
.sidebar-resizer:hover {{ background: #cbd5e1; }}
body.resizing {{ cursor: col-resize; user-select: none; }}
body.sidebar-collapsed .sidebar, body.sidebar-collapsed .sidebar-resizer {{ display: none; }}
.sidebar-head {{ padding: 10px 12px 8px; border-bottom: 1px solid var(--line); }}
.sidebar-head h2 {{ margin: 0 0 6px; font-size: 13px; color: #334155; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 8px; font-size: 11px; color: var(--muted); }}
.legend-item {{ display: inline-flex; align-items: center; gap: 4px; }}
.swatch {{ display: inline-block; width: 10px; height: 10px; border-radius: 2px; border: 1px solid rgba(0,0,0,.08); }}
.swatch.add {{ background: #22c55e; }} .swatch.del {{ background: #ef4444; }} .swatch.mod {{ background: #f59e0b; }}
.change-list {{ flex: 1; overflow: auto; padding: 8px; min-height: 0; }}
.change-list .empty {{ color: var(--muted); font-size: 13px; padding: 10px 4px; }}
button.change {{
  display: block; width: 100%; text-align: left; padding: 8px 9px; margin-bottom: 6px;
  border-radius: 7px; border: 1px solid #e2e8f0; background: #ffffff;
  border-left-width: 4px; transition: background .12s, border-color .12s;
}}
button.change:hover {{ background: #f8fafc; border-color: #cbd5e1; }}
button.change.active {{ background: #f1f5f9; border-color: #94a3b8; }}
button.change.add {{ border-left-color: var(--add); }}
button.change.del {{ border-left-color: var(--del); }}
button.change.mod {{ border-left-color: var(--mod); }}
button.change.section-link {{ border-left-color: #64748b; }}
.change-head {{ display: flex; align-items: baseline; gap: 7px; font-size: 12px; font-weight: 600; color: #1e293b; }}
.change-kind {{ flex: none; font-size: 10px; font-weight: 500; padding: 1px 5px; border-radius: 3px; background: #f1f5f9; color: #475569; }}
button.change.add .change-kind {{ background: var(--add-bg); color: #166534; }}
button.change.del .change-kind {{ background: var(--del-bg); color: #991b1b; }}
button.change.mod .change-kind {{ background: var(--mod-bg); color: #92400e; }}
.tiny {{ margin-left: 5px; color: var(--muted); font-size: 11px; font-weight: 400; }}
.change-detail {{ display: block; margin-top: 4px; color: #475569; font-size: 11px; line-height: 1.45; word-break: break-word; }}
.workspace {{ flex: 1; min-width: 0; display: flex; min-height: 0; }}
.pane {{ flex: 1; min-width: 0; display: flex; flex-direction: column; border-right: 1px solid var(--line); }}
.pane:last-child {{ border-right: none; }}
.pane-head {{
  flex: none; display: flex; align-items: baseline; justify-content: space-between; gap: 10px;
  padding: 7px 12px; background: #f8fafc; border-bottom: 1px solid var(--line);
}}
.pane-title {{ font-size: 12px; font-weight: 600; color: #334155; }}
.pane-file {{ font-size: 11px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.viewport {{ flex: 1; min-height: 0; overflow: auto; background: #fff; padding: 0 10px 24px; }}
.viewport svg {{ display: block; margin: 0 auto; height: auto; max-width: none; }}
.hide-grid .grid {{ display: none; }}
@media (max-width: 1100px) {{
  .sidebar {{ min-width: 150px; }}
  .pane-file {{ display: none; }}
}}
@media (max-width: 800px) {{
  .sidebar {{ display: none; }}
}}
{theme_css}
</style>
</head>
<body class="theme-{theme}{' embedded' if embedded else ''}">
<header class="top">
  <div class="title-row">
    <h1>{escape(header_title)}</h1>
    <span class="subtitle">{escape(subtitle)}</span>
  </div>
  <div class="toolbar">
    <button class="tool" id="zoom-out" type="button">−</button>
    <button class="tool" id="zoom-fit" type="button">适合宽度</button>
    <button class="tool" id="zoom-in" type="button">＋</button>
    {sidebar_control}
    {sync_control}
    <label class="check grid-check"><input type="checkbox" id="show-grid" checked> 网格</label>
    {summary}
  </div>
  {warn_html}
</header>
<main>
  {sidebar}
  <section class="workspace">
    {panes}
  </section>
</main>
<script>
(function() {{
  const panes = Array.from(document.querySelectorAll('.viewport'));
  const syncCheckbox = document.getElementById('sync');
  let syncing = false;
  let suppressSyncUntil = 0;

  function svgInfo(viewport) {{
    const svg = viewport && viewport.querySelector('svg');
    if (!svg) return null;
    return {{ svg, vb: svg.viewBox && svg.viewBox.baseVal ? svg.viewBox.baseVal : null }};
  }}
  function fitAndApply(zoom) {{
    panes.forEach(viewport => {{
      const info = svgInfo(viewport);
      if (!info || !info.vb || !info.vb.width) return;
      const available = Math.max(120, viewport.clientWidth - 24);
      const targetWidth = available * zoom;
      info.svg.style.width = targetWidth + 'px';
      info.svg.style.height = (targetWidth * info.vb.height / info.vb.width) + 'px';
    }});
  }}
  let zoom = 1;
  function setZoom(z) {{
    zoom = Math.min(4, Math.max(0.5, z));
    fitAndApply(zoom);
  }}
  document.getElementById('zoom-in').addEventListener('click', () => setZoom(zoom * 1.18));
  document.getElementById('zoom-out').addEventListener('click', () => setZoom(zoom / 1.18));
  document.getElementById('zoom-fit').addEventListener('click', () => setZoom(1));

  const grid = document.getElementById('show-grid');
  if (grid) grid.addEventListener('change', () => {{
    document.body.classList.toggle('hide-grid', !grid.checked);
  }});

  if (syncCheckbox) {{
    panes.forEach(p => p.addEventListener('scroll', () => {{
      if (!syncCheckbox.checked || syncing || performance.now() < suppressSyncUntil) return;
      const other = panes.find(x => x !== p);
      if (!other) return;
      syncing = true;
      const maxA = Math.max(1, p.scrollHeight - p.clientHeight);
      const maxB = Math.max(1, other.scrollHeight - other.clientHeight);
      other.scrollTop = p.scrollTop / maxA * maxB;
      window.requestAnimationFrame(() => {{ syncing = false; }});
    }}));
  }}

  function scrollToSvgY(viewport, svgY) {{
    const info = svgInfo(viewport);
    if (!info || svgY === null || svgY === undefined) return;
    const rect = info.svg.getBoundingClientRect();
    const viewportRect = viewport.getBoundingClientRect();
    const scale = rect.height / Math.max(info.vb.height, 1);
    // Take the SVG's own top offset inside the scroll container into account,
    // then jump directly.  Smooth scrolling here fights the synchronized
    // scrollback (the two panes have different totals), leaving the viewport
    // somewhere between where it was and the actual change row.
    const svgTopInScroll = rect.top - viewportRect.top + viewport.scrollTop;
    // Leave 70px plus one full row above the target so the top edge of a
    // change (and its orange halo) is never clipped under the pane header.
    const target = svgTopInScroll + svgY * scale - (70 + 50 * scale);
    suppressSyncUntil = performance.now() + 250;
    viewport.scrollTop = Math.max(0, target);
  }}

  const allChangeButtons = Array.from(document.querySelectorAll('#change-list button.change'));
  const changeButtons = allChangeButtons.filter(btn => !btn.classList.contains('section-link'));
  let currentChange = -1;

  function scrollButton(btn) {{
    const oldY = btn.getAttribute('data-old-y');
    const newY = btn.getAttribute('data-new-y');
    const genericY = btn.getAttribute('data-y');
    panes.forEach(viewport => {{
      const side = viewport.getAttribute('data-side');
      let y = side === 'old' ? oldY : newY;
      if (y === null) y = genericY;
      if (y !== null) scrollToSvgY(viewport, parseFloat(y));
    }});
  }}

  function selectChange(index) {{
    if (!changeButtons.length) return false;
    index = ((index % changeButtons.length) + changeButtons.length) % changeButtons.length;
    currentChange = index;
    changeButtons.forEach((btn, i) => btn.classList.toggle('active', i === index));
    scrollButton(changeButtons[index]);
    if (window.chrome && window.chrome.webview) {{
      window.chrome.webview.postMessage({{type: "change", index: index, count: changeButtons.length}});
    }}
    return true;
  }}

  allChangeButtons.forEach(btn => {{
    btn.addEventListener('click', () => {{
      if (changeButtons.includes(btn)) {{
        selectChange(changeButtons.indexOf(btn));
      }} else {{
        allChangeButtons.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        scrollButton(btn);
      }}
    }});
  }});

  window.ladviewChangeCount = () => changeButtons.length;
  window.ladviewCurrentChange = () => currentChange;
  window.ladviewGoto = (index) => selectChange(index);
  window.ladviewNext = () => {{
    if (!changeButtons.length) return false;
    return selectChange(currentChange < 0 ? 0 : currentChange + 1);
  }};
  window.ladviewPrevious = () => {{
    if (!changeButtons.length) return false;
    return selectChange(currentChange <= 0 ? changeButtons.length - 1 : currentChange - 1);
  }};

  document.addEventListener('keydown', (event) => {{
    if (event.key === 'F7') {{
      event.preventDefault();
      window.ladviewPrevious();
    }} else if (event.key === 'F8') {{
      event.preventDefault();
      window.ladviewNext();
    }}
  }});

  // Sidebar: toggle, drag-resize, persisted width.
  (function () {{
    const sidebar = document.querySelector('.sidebar');
    const toggle = document.getElementById('toggle-sidebar');
    const resizer = document.getElementById('sidebar-resizer');
    const MIN_WIDTH = 150;
    const MAX_WIDTH = 460;
    function setCollapsed(collapsed) {{
      document.body.classList.toggle('sidebar-collapsed', collapsed);
      if (toggle) {{ toggle.textContent = collapsed ? '显示变更' : '隐藏变更'; }}
      try {{ localStorage.setItem('ladview.sidebarCollapsed', collapsed ? '1' : '0'); }} catch (e) {{}}
    }}
    if (toggle) {{
      try {{ setCollapsed(localStorage.getItem('ladview.sidebarCollapsed') === '1'); }} catch (e) {{}}
      toggle.addEventListener('click', () => setCollapsed(!document.body.classList.contains('sidebar-collapsed')));
    }}
    function applyWidth(px) {{
      const w = Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, Math.round(px)));
      document.body.style.setProperty('--sidebar-width', w + 'px');
      return w;
    }}
    if (sidebar && resizer) {{
      try {{
        const saved = parseInt(localStorage.getItem('ladview.sidebarWidth') || '', 10);
        if (Number.isFinite(saved) && saved >= MIN_WIDTH && saved <= MAX_WIDTH) applyWidth(saved);
      }} catch (e) {{}}
      let dragging = false, startX = 0, startWidth = 0;
      resizer.addEventListener('pointerdown', (e) => {{
        dragging = true;
        startX = e.clientX;
        startWidth = sidebar.getBoundingClientRect().width;
        document.body.classList.add('resizing');
        try {{ resizer.setPointerCapture(e.pointerId); }} catch (err) {{}}
        e.preventDefault();
      }});
      resizer.addEventListener('pointermove', (e) => {{
        if (!dragging) return;
        applyWidth(startWidth + (e.clientX - startX));
      }});
      function endDrag() {{
        if (!dragging) return;
        dragging = false;
        document.body.classList.remove('resizing');
        try {{ localStorage.setItem('ladview.sidebarWidth', String(Math.round(sidebar.getBoundingClientRect().width))); }} catch (e) {{}}
      }}
      resizer.addEventListener('pointerup', endDrag);
      resizer.addEventListener('pointercancel', endDrag);
      resizer.addEventListener('dblclick', () => {{
        applyWidth(220);
        try {{ localStorage.removeItem('ladview.sidebarWidth'); }} catch (e) {{}}
      }});
    }}
  }})();

  window.addEventListener('resize', () => fitAndApply(zoom));
  window.requestAnimationFrame(() => fitAndApply(zoom));
  setTimeout(() => fitAndApply(zoom), 150);
}})();
</script>
</body>
</html>
"""


def build_error_html(title: str, message: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:"Segoe UI","Microsoft YaHei",sans-serif;background:#eef2f7;color:#1e293b;padding:32px}}pre{{background:#fff;border:1px solid #dbe3ee;border-radius:8px;padding:16px;white-space:pre-wrap;line-height:1.5}}{theme_css}
</style>
</head><body><h1>{escape(title)}</h1><pre>{escape(message)}</pre></body></html>"""
