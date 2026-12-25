"""Standalone HTML pages for single-view and side-by-side ladder diffs."""

from __future__ import annotations

from html import escape
from typing import Dict, List, Optional, Sequence, Tuple

from .diffing import Change, DiffResult, group_changes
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
    old_source = change.old_display_y if change.old_display_y is not None else change.old_y
    new_source = change.new_display_y if change.new_display_y is not None else change.new_y
    old_y = _layout_y(old_layout, change.section_key, "section" if change.kind == "section" else "row", old_source)
    new_y = _layout_y(new_layout, change.section_key, "section" if change.kind == "section" else "row", new_source)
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
    elif change.row_count and change.row_count > 1:
        if change.new_y is not None:
            end = change.new_end_y if change.new_end_y is not None else change.new_y
            label = f"{escape(change.section_title)}<span class=\"tiny\">行 {change.new_y + row_base}–{end + row_base}</span>"
        else:
            end = change.old_end_y if change.old_end_y is not None else change.old_y
            label = f"{escape(change.section_title)}<span class=\"tiny\">行 {change.old_y + row_base}–{end + row_base}</span>"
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


EDIT_CSS = '\n#ladview-save, #ladview-reload { display: none; }\nbody.ladview-editable #ladview-save, body.ladview-editable #ladview-reload { display: inline-block; }\nbody.ladview-editable #ladview-save { background: #eff6ff; border-color: #93c5fd; color: #1d4ed8; position: relative; }\nbody.ladview-editable #ladview-save.dirty::after {\n  content: "*"; position: absolute; top: -13px; right: -3px; color: #d97706;\n  font-size: 15px; line-height: 1; font-weight: 700;\n}\nbody.ladview-editable #ladview-reload { background: #fff; }\nbody.ladview-editable .viewport .mlc-cell,\nbody.ladview-editable .viewport .mlc-comment-row { cursor: pointer; }\n.mlc-cell.selected .mlc-cell-hit, .mlc-comment-row.selected .mlc-comment-hit {\n  stroke: #2563eb; stroke-width: 2;\n}\n.mlc-cell.edited .mlc-cell-hit { stroke: #2563eb; stroke-width: 1.5; stroke-dasharray: 4 2; }\n.mlc-cell.selected .mlc-cell-hit { stroke-dasharray: none; stroke-width: 2; }\n.ladview-menu { position: fixed; z-index: 1000; min-width: 214px; padding: 5px; background: #fff;\n  border: 1px solid #cbd5e1; border-radius: 8px; box-shadow: 0 10px 28px rgba(15,23,42,.18); }\n.ladview-menu[hidden] { display: none; }\n.ladview-menu button { display: block; width: 100%; border: 0; background: transparent; text-align: left;\n  padding: 7px 9px; border-radius: 5px; color: #1e293b; font: inherit; font-size: 12px; cursor: pointer; }\n.ladview-menu button:hover { background: #eff6ff; }\n.ladview-menu button.danger { color: #b91c1c; }\n.ladview-menu hr { border: 0; border-top: 1px solid #e2e8f0; margin: 4px 2px; }\n.ladview-menu button:disabled { opacity: .4; pointer-events: none; }\n.ladview-dialog { position: fixed; inset: 0; z-index: 1100; background: rgba(15,23,42,.35);\n  display: flex; align-items: center; justify-content: center; padding: 20px; }\n.ladview-dialog[hidden] { display: none; }\n.ladview-dialog-card { width: min(500px, 100%); background: #fff; border-radius: 11px;\n  box-shadow: 0 20px 50px rgba(15,23,42,.3); padding: 16px; }\n.ladview-dialog-card h3 { margin: 0 0 10px; font-size: 15px; color: #0f172a; }\n.ladview-dialog-sub { color: #64748b; font-size: 11px; margin: -4px 0 10px; word-break: break-all; }\n.ladview-field { display: flex; flex-direction: column; gap: 4px; margin: 9px 0; font-size: 12px; color: #334155; }\n.ladview-field input, .ladview-field select, .ladview-field textarea {\n  width: 100%; border: 1px solid #cbd5e1; border-radius: 6px; padding: 7px 9px; font: inherit; color: #0f172a; background: #fff; }\n.ladview-field textarea { min-height: 76px; resize: vertical; }\n.ladview-dialog-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }\n.ladview-dialog-actions button { height: 32px; padding: 0 16px; border-radius: 6px; border: 1px solid #cbd5e1; background: #fff; cursor: pointer; }\n.ladview-dialog-actions button.primary { background: #2563eb; border-color: #2563eb; color: #fff; }\n\n#ladview-parts[disabled] { opacity: .45; cursor: not-allowed; }\n#ladview-parts.armed { background: #fef3c7; border-color: #f59e0b; color: #92400e; }\nbody.ladview-armed .viewport[data-side="new"] .mlc-cell { cursor: crosshair; }\n.ladview-menu-heading { padding: 6px 9px 3px; font-size: 10px; color: #94a3b8; font-weight: 600; letter-spacing: .4px; }\n'

EDIT_CONTROLS = '\n    <label class="check ladview-edit-mode-label"><input type="checkbox" id="ladview-edit-mode"> 编辑模式</label>\n    <button class="tool" id="ladview-parts" type="button" title="选择要添加的元件" disabled>元件 ▾</button>\n    <button class="tool" id="ladview-save" type="button" title="把右侧编辑写回新版本 .lad">保存</button>\n    <button class="tool" id="ladview-reload" type="button" title="丢弃右侧未保存的编辑并重新对比">重载</button>\n'

EDIT_MARKUP = '\n<div id="ladview-menu" class="ladview-menu" hidden></div>\n<div id="ladview-parts-menu" class="ladview-menu" hidden></div>\n<div id="ladview-dialog" class="ladview-dialog" hidden>\n  <div class="ladview-dialog-card">\n    <h3 id="ladview-dialog-title">编辑元件</h3>\n    <div id="ladview-dialog-body"></div>\n    <div class="ladview-dialog-actions">\n      <button type="button" class="tool" id="ladview-dialog-cancel">取消</button>\n      <button type="button" class="tool primary" id="ladview-dialog-ok">确定</button>\n    </div>\n  </div>\n</div>\n'

EDIT_SCRIPT = '<script>\n(function() {\n  const host = window.chrome && window.chrome.webview;\n  if (!host) return;\n  const newViewport = document.querySelector(\'.viewport[data-side="new"]\');\n  const oldViewport = document.querySelector(\'.viewport[data-side="old"]\');\n  if (!newViewport) return;\n  const firstCell = newViewport.querySelector(\'g.mlc-cell, g.mlc-comment-row\');\n  if (!firstCell) return;\n\n  const menu = document.getElementById(\'ladview-menu\');\n  const dialog = document.getElementById(\'ladview-dialog\');\n  const dialogTitle = document.getElementById(\'ladview-dialog-title\');\n  const dialogBody = document.getElementById(\'ladview-dialog-body\');\n  const dialogOk = document.getElementById(\'ladview-dialog-ok\');\n  const dialogCancel = document.getElementById(\'ladview-dialog-cancel\');\n  const saveBtn = document.getElementById(\'ladview-save\');\n  const reloadBtn = document.getElementById(\'ladview-reload\');\n  const editModeToggle = document.getElementById(\'ladview-edit-mode\');\n  const partsBtn = document.getElementById(\'ladview-parts\');\n  const partsMenu = document.getElementById(\'ladview-parts-menu\');\n  const SVGNS = \'http://www.w3.org/2000/svg\';\n  const COL_W = 60, ROW_H = 50;\n  const functionGroups = new Set([\'Function\',\'Timer\',\'Counter\',\'Axis\',\'Coord\',\'Tool\',\'Keyscan\',\'FileSys\',\'RS232\',\'External\']);\n  let dialogSubmit = null;\n  let selected = null;\n  let editMode = false;\n  let armedPart = null;\n\n  document.body.classList.add(\'ladview-editable\');\n  if (saveBtn) saveBtn.addEventListener(\'click\', () => host.postMessage({type: \'ladview-save\'}));\n  if (reloadBtn) reloadBtn.addEventListener(\'click\', () => host.postMessage({type: \'ladview-reload\'}));\n\n  function setDirty(dirty) {\n    if (!saveBtn) return;\n    saveBtn.classList.toggle(\'dirty\', !!dirty);\n    saveBtn.title = dirty ? \'保存（有未保存修改）\' : \'把右侧编辑写回新版本 .lad\';\n    saveBtn.setAttribute(\'aria-label\', dirty ? \'保存（有未保存修改）\' : \'保存\');\n  }\n  window.ladviewSetDirty = setDirty;\n\n  function closeMenu() { menu.hidden = true; menu.innerHTML = \'\'; }\n  function closeDialog() { dialog.hidden = true; dialogBody.innerHTML = \'\'; dialogSubmit = null; }\n  document.addEventListener(\'click\', (e) => { if (!menu.hidden && !menu.contains(e.target)) closeMenu(); });\n  document.addEventListener(\'keydown\', (e) => { if (e.key === \'Escape\') { closeMenu(); closeDialog(); if (partsMenu) partsMenu.hidden = true; setArmed(null); } });\n  dialogCancel.addEventListener(\'click\', closeDialog);\n  dialog.addEventListener(\'mousedown\', (e) => { if (e.target === dialog) closeDialog(); });\n\n  function openDialog(title, bodyBuilder, submit) {\n    dialogTitle.textContent = title;\n    dialogBody.innerHTML = \'\';\n    bodyBuilder(dialogBody);\n    dialogSubmit = submit;\n    dialog.hidden = false;\n  }\n  dialogOk.addEventListener(\'click\', () => {\n    if (dialogSubmit && dialogSubmit() !== false) closeDialog();\n  });\n\n  function field(label, el) {\n    const wrap = document.createElement(\'label\');\n    wrap.className = \'ladview-field\';\n    const span = document.createElement(\'span\');\n    span.textContent = label;\n    wrap.appendChild(span);\n    wrap.appendChild(el);\n    return wrap;\n  }\n  function input(value, placeholder) {\n    const el = document.createElement(\'input\');\n    el.type = \'text\';\n    el.value = value || \'\';\n    el.placeholder = placeholder || \'\';\n    return el;\n  }\n  function svg(name, attrs, text) {\n    const n = document.createElementNS(SVGNS, name);\n    if (attrs) {\n      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);\n    }\n    if (text !== undefined && text !== null) n.textContent = text;\n    return n;\n  }\n  function fitText(text, maxChars) {\n    text = String(text === undefined || text === null ? \'\' : text);\n    if (text.length <= maxChars) return text;\n    return text.slice(0, Math.max(1, maxChars - 1)) + \'…\';\n  }\n  function selectElement(el) {\n    if (selected === el) return;\n    if (selected) selected.classList.remove(\'selected\');\n    selected = el;\n    if (el) el.classList.add(\'selected\');\n  }\n  function cellState(g) {\n    const d = g.dataset;\n    let opts = [];\n    try { opts = JSON.parse(d.typeoptions || \'[]\'); } catch (e) { opts = []; }\n    if (opts && !Array.isArray(opts)) opts = [opts];\n    return {\n      row: parseInt(d.row, 10), cell: parseInt(d.cell, 10),\n      group: d.group || \'\', bi: d.bi === \'1\',\n      images: (d.images || \'\').split(\',\').filter(Boolean),\n      operand: d.operand || \'\', operand2: d.operand2 || \'\',\n      title: d.title || \'\', shortComment: d.shortcomment || \'\', shortComment2: d.shortcomment2 || \'\',\n      connect: parseInt(d.connect || \'0\', 10), opcode: parseInt(d.opcode || \'0\', 10),\n      nfunc: parseInt(d.nfunc || \'0\', 10), op1mode: d.op1mode || \'\', op2mode: d.op2mode || \'\',\n      status: d.status || \'\', typeOptions: opts, edited: g.classList.contains(\'edited\')\n    };\n  }\n  function writeCellData(g, st) {\n    const d = g.dataset;\n    d.group = st.group || \'\';\n    d.images = (st.images || []).join(\',\');\n    d.operand = st.operand || \'\';\n    d.operand2 = st.operand2 || \'\';\n    d.title = st.title || \'\';\n    d.shortcomment = st.shortComment || \'\';\n    d.shortcomment2 = st.shortComment2 || \'\';\n    d.connect = String(st.connect || 0);\n    d.opcode = String(st.opcode || 0);\n    d.nfunc = String(st.nfunc || 0);\n    d.op1mode = st.op1mode || \'\';\n    d.op2mode = st.op2mode || \'\';\n    d.typeoptions = JSON.stringify(st.typeOptions || []);\n    d.bi = st.bi ? \'1\' : \'0\';\n    d.status = st.status || \'\';\n  }\n  function cellTooltip(st) {\n    if (st.group === \'Contact\' || st.group === \'Coil\') return st.operand || \'\';\n    if (functionGroups.has(st.group)) {\n      return [st.title, st.operand, st.operand2].filter(Boolean).join(\' \');\n    }\n    if (st.group === \'Flow\') return st.title || \'流程\';\n    if (st.group === \'HorizontalLink\') return \'水平连接线\';\n    if (st.group === \'Null\') return \'空单元格\';\n    return st.group || \'\';\n  }\n  function renderCell(g, st) {\n    const wasSelected = g.classList.contains(\'selected\');\n    const x = parseFloat(g.dataset.x) || 0;\n    const y = parseFloat(g.dataset.y) || 0;\n    let w = parseFloat(g.dataset.w) || COL_W;\n    const span = Math.max(1, st.images.length);\n    w = Math.max(w, span * COL_W);\n    writeCellData(g, st);\n    g.dataset.w = String(w);\n    let cls = \'mlc-cell\';\n    if (st.status) cls += \' \' + st.status;\n    if (st.edited) cls += \' edited\';\n    if (wasSelected) cls += \' selected\';\n    g.setAttribute(\'class\', cls);\n    while (g.firstChild) g.removeChild(g.firstChild);\n    g.appendChild(svg(\'title\', {}, cellTooltip(st)));\n    if (st.status) {\n      g.appendChild(svg(\'rect\', {class: \'mlc-cell-bg \' + st.status, x: x, y: y, width: w, height: ROW_H}));\n    }\n    st.images.forEach((image, k) => {\n      g.appendChild(svg(\'use\', {href: \'#mlc-\' + image, x: x + k * COL_W, y: y}));\n    });\n    if (st.connect & 4) {\n      g.appendChild(svg(\'line\', {class: \'mlc-wire\', x1: x + 1, y1: y, x2: x + 1, y2: y + ROW_H / 2}));\n    }\n    if (st.connect & 8) {\n      g.appendChild(svg(\'line\', {class: \'mlc-wire\', x1: x + 1, y1: y + ROW_H / 2, x2: x + 1, y2: y + ROW_H}));\n    }\n    if (st.group === \'Contact\' || st.group === \'Coil\') {\n      g.appendChild(svg(\'text\', {class: \'mlc-label\', x: x + 7, y: y + 46.5}, fitText(st.operand, 16)));\n      if (st.shortComment) {\n        g.appendChild(svg(\'text\', {class: \'mlc-label\', x: x + 2, y: y + 12.5}, fitText(st.shortComment, 14)));\n      }\n    } else if (functionGroups.has(st.group)) {\n      const words = (st.title || \'\').split(/\\s+/).filter(Boolean);\n      words.forEach((word, line) => {\n        g.appendChild(svg(\'text\', {class: \'mlc-func-title\', x: x + 10, y: y + 16.5 + 13.0 * line}, fitText(word, 14)));\n      });\n      g.appendChild(svg(\'text\', {class: \'mlc-func-op\', x: x + 57, y: y + 14.5}, fitText(st.operand, 24)));\n      g.appendChild(svg(\'text\', {class: \'mlc-func-op\', x: x + 57, y: y + 28.5}, fitText(st.operand2, 24)));\n    } else if (st.group === \'Flow\') {\n      g.appendChild(svg(\'text\', {class: \'mlc-func-title\', x: x + 32, y: y + 28.5}, fitText(st.title, 16)));\n    }\n    if (st.status) {\n      g.appendChild(svg(\'rect\', {class: \'mlc-outline \' + st.status, x: x + 1, y: y + 1, width: w - 2, height: ROW_H - 2}));\n    }\n    g.appendChild(svg(\'rect\', {class: \'mlc-cell-hit\', x: x, y: y, width: w, height: ROW_H}));\n  }\n  function renderCommentRow(g, text, edited) {\n    const row = parseInt(g.dataset.row, 10);\n    g.dataset.comment = text || \'\';\n    if (edited) g.classList.add(\'edited\');\n    const t = g.querySelector(\'text.mlc-comment\');\n    if (t) {\n      let shown = text || \'\';\n      if (shown && !(shown.startsWith(\'{\') && shown.endsWith(\'}\'))) shown = \'{\' + shown + \'}\';\n      t.textContent = shown;\n    }\n  }\n  function findCell(row, cell) {\n    return newViewport.querySelector(\'g.mlc-cell[data-row="\' + row + \'"][data-cell="\' + cell + \'"]\');\n  }\n  function findOldCell(row, cell) {\n    return oldViewport ? oldViewport.querySelector(\'g.mlc-cell[data-row="\' + row + \'"][data-cell="\' + cell + \'"]\') : null;\n  }\n  function copyContent(dst, src) {\n    dst.group = src.group;\n    dst.bi = src.bi;\n    dst.images = src.images.slice();\n    dst.operand = src.operand;\n    dst.operand2 = src.operand2;\n    dst.title = src.title;\n    dst.shortComment = src.shortComment;\n    dst.shortComment2 = src.shortComment2;\n    dst.connect = src.connect;\n    dst.opcode = src.opcode;\n    dst.nfunc = src.nfunc;\n    dst.op1mode = src.op1mode;\n    dst.op2mode = src.op2mode;\n    dst.typeOptions = src.typeOptions.slice();\n  }\n  function applyLocalEdit(edit) {\n    const row = parseInt(edit.row, 10);\n    if (edit.action === \'row-edit\') {\n      const cg = newViewport.querySelector(\'g.mlc-comment-row[data-row="\' + row + \'"]\');\n      if (cg) renderCommentRow(cg, edit.comment || \'\', true);\n      return;\n    }\n    if (edit.action === \'use-left\') {\n      const rowCell = newViewport.querySelector(\'g.mlc-cell[data-row="\' + row + \'"]\');\n      const rowComment = newViewport.querySelector(\'g.mlc-comment-row[data-row="\' + row + \'"]\');\n      const rowDisplay = rowCell ? rowCell.dataset.displayRow : (rowComment ? rowComment.dataset.displayRow : null);\n      const display = rowDisplay !== null && rowDisplay !== undefined && rowDisplay !== \'\' ? rowDisplay : null;\n      if (edit.scope === \'row\') {\n        if (oldViewport && display !== null) {\n          oldViewport.querySelectorAll(\'g.mlc-cell[data-display-row="\' + display + \'"]\').forEach(oc => {\n            const rc = newViewport.querySelector(\'g.mlc-cell[data-display-row="\' + display + \'"][data-cell="\' + oc.dataset.cell + \'"]\');\n            if (!rc) return;\n            const st = cellState(rc);\n            copyContent(st, cellState(oc));\n            st.edited = true;\n            renderCell(rc, st);\n          });\n          const oc = oldViewport.querySelector(\'g.mlc-comment-row[data-display-row="\' + display + \'"]\');\n          const rc = newViewport.querySelector(\'g.mlc-comment-row[data-display-row="\' + display + \'"]\');\n          if (oc && rc) renderCommentRow(rc, oc.dataset.comment || \'\', true);\n        }\n      } else {\n        const ci = parseInt(edit.cell, 10);\n        const rc = findCell(row, ci);\n        const displayForCell = rc ? rc.dataset.displayRow : display;\n        const oc = (oldViewport && displayForCell !== null && displayForCell !== undefined && displayForCell !== \'\')\n          ? oldViewport.querySelector(\'g.mlc-cell[data-display-row="\' + displayForCell + \'"][data-cell="\' + ci + \'"]\')\n          : null;\n        if (rc && oc) {\n          const st = cellState(rc);\n          copyContent(st, cellState(oc));\n          st.edited = true;\n          renderCell(rc, st);\n        }\n      }\n      return;\n    }\n    const g = findCell(row, parseInt(edit.cell, 10));\n    if (!g) return;\n    const st = cellState(g);\n    if (edit.action === \'place\') {\n      const source = findCell(parseInt(edit.sourceRow, 10), parseInt(edit.sourceCell, 10));\n      if (!source) return;\n      const src = cellState(source);\n      const targetWasBi = st.bi;\n      const srcBi = src.bi || src.images.length >= 2;\n      const targetConnect = st.connect;\n      copyContent(st, src);\n      st.connect = targetConnect;\n      if (edit.typeOpcode !== undefined) {\n        const opt = (st.typeOptions || []).find(o => parseInt(o.opcode, 10) === parseInt(edit.typeOpcode, 10));\n        if (opt) {\n          st.group = opt.kind || st.group;\n          st.images = (Array.isArray(opt.images) ? opt.images : [opt.images]).map(String);\n          st.opcode = parseInt(opt.opcode, 10);\n          st.nfunc = parseInt(opt.nFunc, 10) || 0;\n          st.op1mode = opt.op1Mode || st.op1mode;\n          st.op2mode = opt.op2Mode || st.op2mode;\n        }\n      }\n      st.operand = edit.operand !== undefined ? edit.operand : defaultOperand(st.op1mode, src.operand);\n      st.operand2 = srcBi ? (edit.operand2 !== undefined ? edit.operand2 : defaultOperand(st.op2mode, src.operand2)) : \'\';\n      st.shortComment = \'\';\n      st.shortComment2 = \'\';\n      if (srcBi && !targetWasBi) {\n        const next = findCell(row, parseInt(edit.cell, 10) + 1);\n        if (next) next.style.display = \'none\';\n        st.bi = true;\n      } else if (!srcBi && targetWasBi) {\n        st.images = [src.images[0] || \'1033\', \'1033\'];\n        st.bi = true;\n      } else {\n        st.bi = srcBi;\n      }\n      g.dataset.w = st.bi ? \'120\' : \'60\';\n      st.edited = true;\n      renderCell(g, st);\n      return;\n    }\n    if (edit.action === \'edit\') {\n      if (edit.typeOpcode !== undefined) {\n        const opt = (st.typeOptions || []).find(o => parseInt(o.opcode, 10) === parseInt(edit.typeOpcode, 10));\n        if (opt) {\n          st.group = opt.kind || st.group;\n          st.images = (Array.isArray(opt.images) ? opt.images : [opt.images]).map(String);\n          st.opcode = parseInt(opt.opcode, 10);\n          st.nfunc = parseInt(opt.nFunc, 10) || 0;\n          st.op1mode = opt.op1Mode || st.op1mode;\n          st.op2mode = opt.op2Mode || st.op2mode;\n        }\n      }\n      if (edit.operand !== undefined) st.operand = edit.operand;\n      if (edit.operand2 !== undefined) st.operand2 = edit.operand2;\n    } else if (edit.action === \'delete\' || edit.action === \'add-line\') {\n      const isWire = st.group === \'HorizontalLink\';\n      if (edit.action === \'delete\' && isWire) {\n        st.group = \'Null\';\n        st.images = st.bi ? [\'1000\', \'1000\'] : [\'1000\'];\n      } else {\n        st.group = \'HorizontalLink\';\n        st.images = st.bi ? [\'1033\', \'1033\'] : [\'1033\'];\n      }\n      st.operand = \'\'; st.operand2 = \'\'; st.title = \'\';\n      st.shortComment = \'\'; st.shortComment2 = \'\';\n      st.op1mode = \'\'; st.op2mode = \'\'; st.typeOptions = [];\n    } else if (edit.action === \'clear-cell\') {\n      st.group = \'Null\';\n      st.images = st.bi ? [\'1000\', \'1000\'] : [\'1000\'];\n      st.operand = \'\'; st.operand2 = \'\'; st.title = \'\';\n      st.shortComment = \'\'; st.shortComment2 = \'\';\n      st.op1mode = \'\'; st.op2mode = \'\'; st.typeOptions = [];\n    } else if (edit.action === \'vertical\') {\n      const up = !!edit.up, down = !!edit.down;\n      if (!up && !down) st.connect &= ~12;\n      else {\n        if (up) st.connect |= 4;\n        if (down) st.connect |= 8;\n      }\n      renderCell(g, st);\n      const neighbors = [];\n      if (up) neighbors.push([row - 1, 8]);\n      if (down) neighbors.push([row + 1, 4]);\n      if (!up && !down) neighbors.push([row - 1, 8], [row + 1, 4]);\n      neighbors.forEach(([nr, bit]) => {\n        const n = findCell(nr, parseInt(edit.cell, 10));\n        if (!n) return;\n        const ns = cellState(n);\n        if (!up && !down) ns.connect &= ~bit;\n        else ns.connect |= bit;\n        renderCell(n, ns);\n      });\n      return;\n    }\n    st.edited = true;\n    renderCell(g, st);\n  }\n\n  function sendEdit(edit, row) {\n    try { applyLocalEdit(edit); } catch (e) { console.error(e); }\n    setDirty(true);\n    host.postMessage({type: \'ladview-edit\', edit: edit, row: row === undefined ? null : row});\n  }\n\n  function groupLabel(group, title) {\n    if (group === \'Contact\') return \'触点\';\n    if (group === \'Coil\') return \'线圈\';\n    if (group === \'Timer\') return \'定时器\';\n    if (group === \'Counter\') return \'计数器\';\n    if (group === \'Axis\') return \'轴指令\';\n    if (group === \'Coord\') return \'坐标指令\';\n    if (group === \'Tool\') return \'刀具指令\';\n    if (group === \'Keyscan\') return \'键扫指令\';\n    if (group === \'FileSys\') return \'文件指令\';\n    if (group === \'RS232\') return \'串口指令\';\n    if (group === \'External\') return \'外部指令\';\n    if (group === \'Function\') return title || \'功能块\';\n    if (group === \'Flow\') return title || \'流程\';\n    if (group === \'HorizontalLink\') return \'水平连接线\';\n    if (group === \'Null\') return \'空单元格\';\n    return group || \'元件\';\n  }\n  function dialogTitleFor(group, title) {\n    return \'编辑\' + groupLabel(group, title);\n  }\n  function fieldLabels(group, title, op2mode) {\n    switch (group) {\n      case \'Contact\': return [\'触点地址\'];\n      case \'Coil\': return [\'线圈地址\'];\n      case \'Timer\': return [\'定时器编号\', op2mode === \'ConstValue\' ? \'计时值\' : \'计时寄存器\'];\n      case \'Counter\': return [\'计数器编号\', op2mode === \'ConstValue\' ? \'计数值\' : \'计数寄存器\'];\n      case \'Axis\': return [\'轴号\', \'参数\'];\n      case \'Coord\': return [\'坐标轴\', \'参数\'];\n      case \'Tool\': return [\'刀具号\', \'参数\'];\n      case \'Keyscan\': return [\'键扫号\', \'参数\'];\n      case \'FileSys\': return [\'文件号\', \'参数\'];\n      case \'RS232\': return [\'站号\', \'参数\'];\n      case \'External\': return [\'外部信号\', \'参数\'];\n      case \'Function\': {\n        const t = (title || \'\').toUpperCase();\n        if (t.indexOf(\'CMP\') >= 0) return [\'比较值\', op2mode === \'ConstValue\' ? \'比较值 2\' : \'比较寄存器\'];\n        if (t.indexOf(\'MOV\') >= 0) return [\'源\', \'目标\'];\n        return [\'数值 1\', \'数值 2\'];\n      }\n      default: return [\'操作数 1\', \'操作数 2\'];\n    }\n  }\n  function operandDisplay(mode, text) {\n    if (!text) return \'\';\n    switch (mode) {\n      case \'Timer\': return text.replace(/^TM/i, \'\');\n      case \'Counter\': return text.replace(/^CT/i, \'\');\n      case \'ConstValue\': return text.replace(/^#/, \'\');\n      case \'Register\': return text.replace(/^(@?)R/i, \'$1\');\n      case \'DeviceNameLead\': return text.replace(/^[A-Za-z]+/, \'\');\n      case \'PLCBits\': return /^R/i.test(text) ? text.replace(/^R/i, \'\') : text;\n      default: return text;\n    }\n  }\n  function operandFull(mode, value, current) {\n    value = String(value === undefined || value === null ? \'\' : value).trim();\n    if (!value) return \'\';\n    switch (mode) {\n      case \'Timer\': return \'TM\' + value.replace(/^TM/i, \'\');\n      case \'Counter\': return \'CT\' + value.replace(/^CT/i, \'\');\n      case \'ConstValue\': return \'#\' + value.replace(/^#/, \'\');\n      case \'Register\':\n        if (value.startsWith(\'@\')) return \'@R\' + value.replace(/^@R?/i, \'\');\n        return \'R\' + value.replace(/^R/i, \'\');\n      case \'DeviceNameLead\': {\n        const m = (current || \'\').match(/^[A-Za-z]+/);\n        return (m ? m[0] : \'\') + value.replace(/^[A-Za-z]+/, \'\');\n      }\n      case \'PLCBits\':\n        if (/^R/i.test(current || \'\') && /^\\d/.test(value)) return \'R\' + value;\n        return value;\n      default: return value;\n    }\n  }\n  function defaultOperand(mode, current) {\n    if (mode === \'Timer\') return \'TM0\';\n    if (mode === \'Counter\') return \'CT0\';\n    if (mode === \'ConstValue\') return \'#0\';\n    if (mode === \'Register\') return \'R0\';\n    if (mode === \'PLCBits\') return \'A0\';\n    if (mode === \'DeviceNameLead\') {\n      const m = String(current || \'\').match(/^[A-Za-z]+/);\n      return (m ? m[0] : \'\') + \'0\';\n    }\n    return \'\';\n  }\n  function inputPlaceholder(mode) {\n    if (mode === \'Timer\') return \'例如 73\';\n    if (mode === \'Counter\') return \'例如 12\';\n    if (mode === \'ConstValue\') return \'例如 15\';\n    if (mode === \'Register\') return \'例如 6079\';\n    if (mode === \'DeviceNameLead\') return \'例如 2\';\n    if (mode === \'PLCBits\') return \'例如 A124\';\n    return \'操作数\';\n  }\n  function isComponent(group) {\n    return functionGroups.has(group) || group === \'Contact\' || group === \'Coil\' || group === \'Flow\';\n  }\n\n  function openCellDialog(cell) {\n    const d = cell.dataset;\n    const row = parseInt(d.row, 10), ci = parseInt(d.cell, 10);\n    const group = d.group || \'\';\n    if (!isComponent(group)) {\n      openDialog(\'编辑元件\', (body) => {\n        const p = document.createElement(\'div\');\n        p.className = \'ladview-dialog-sub\';\n        p.textContent = \'这个单元格不是可编辑元件，可以用右键菜单添加横线或转换类型。\';\n        body.appendChild(p);\n      }, () => true);\n      return;\n    }\n    if (group === \'Flow\') {\n      openDialog(dialogTitleFor(group, d.title), (body) => {\n        const p = document.createElement(\'div\');\n        p.className = \'ladview-dialog-sub\';\n        p.textContent = \'行 \' + (row + 1) + \' · 列 \' + (ci + 1) + \' · \' + (d.title || \'流程\');\n        body.appendChild(p);\n        const p2 = document.createElement(\'div\');\n        p2.className = \'ladview-dialog-sub\';\n        p2.textContent = \'这个流程元件没有可编辑的参数。\';\n        body.appendChild(p2);\n      }, () => true);\n      return;\n    }\n    let opts = [];\n    try { opts = JSON.parse(d.typeoptions || \'[]\'); } catch (e) { opts = []; }\n    if (opts && !Array.isArray(opts)) opts = [opts];\n    const curOpcode = parseInt(d.opcode || \'0\', 10);\n    const labels = fieldLabels(group, d.title, d.op2mode || \'\');\n    const op1mode = d.op1mode || \'\';\n    const op2mode = d.op2mode || \'\';\n    let typeSel = null, op1 = null, op2 = null;\n    openDialog(dialogTitleFor(group, d.title), (body) => {\n      const sub = document.createElement(\'div\');\n      sub.className = \'ladview-dialog-sub\';\n      sub.textContent = \'行 \' + (row + 1) + \' · 列 \' + (ci + 1) + \' · \' + groupLabel(group, d.title)\n        + (d.title && group !== \'Function\' ? \' · \' + d.title : \'\');\n      body.appendChild(sub);\n      if (opts.length > 1) {\n        typeSel = document.createElement(\'select\');\n        opts.forEach((o, idx) => {\n          const opt = document.createElement(\'option\');\n          opt.value = String(o.opcode);\n          opt.textContent = o.label || (\'类型 \' + idx);\n          if (parseInt(o.opcode, 10) === curOpcode) opt.selected = true;\n          typeSel.appendChild(opt);\n        });\n        body.appendChild(field(group === \'Coil\' ? \'线圈类型\' : \'触点类型\', typeSel));\n      }\n      if (group === \'Contact\' || group === \'Coil\') {\n        op1 = input(operandDisplay(op1mode, d.operand || \'\'), inputPlaceholder(op1mode));\n        body.appendChild(field(labels[0], op1));\n      } else if (functionGroups.has(group)) {\n        op1 = input(operandDisplay(op1mode, d.operand || \'\'), inputPlaceholder(op1mode));\n        body.appendChild(field(labels[0], op1));\n        op2 = input(operandDisplay(op2mode, d.operand2 || \'\'), inputPlaceholder(op2mode));\n        body.appendChild(field(labels[1], op2));\n      }\n    }, () => {\n      const edit = {action: \'edit\', row: row, cell: ci};\n      if (typeSel) edit.typeOpcode = parseInt(typeSel.value, 10);\n      if (op1) edit.operand = operandFull(op1mode, op1.value, d.operand || \'\');\n      if (op2) edit.operand2 = operandFull(op2mode, op2.value, d.operand2 || \'\');\n      sendEdit(edit, row);\n      return true;\n    });\n  }\n\n  function openCommentDialog(group) {\n    const row = parseInt(group.dataset.row, 10);\n    let ta = null;\n    openDialog(\'编辑行注释\', (body) => {\n      const sub = document.createElement(\'div\');\n      sub.className = \'ladview-dialog-sub\';\n      sub.textContent = \'行 \' + (row + 1);\n      body.appendChild(sub);\n      ta = document.createElement(\'textarea\');\n      ta.value = group.dataset.comment || \'\';\n      body.appendChild(field(\'注释\', ta));\n    }, () => {\n      sendEdit({action: \'row-edit\', row: row, comment: ta.value}, row);\n      return true;\n    });\n  }\n\n  function openMenu(x, y, items) {\n    menu.innerHTML = \'\';\n    items.forEach((item) => {\n      if (item === \'-\') { menu.appendChild(document.createElement(\'hr\')); return; }\n      const b = document.createElement(\'button\');\n      b.type = \'button\';\n      b.textContent = item.label;\n      if (item.danger) b.classList.add(\'danger\');\n      if (item.disabled) b.disabled = true;\n      b.addEventListener(\'click\', () => { closeMenu(); item.fn(); });\n      menu.appendChild(b);\n    });\n    menu.hidden = false;\n    const rect = menu.getBoundingClientRect();\n    menu.style.left = Math.max(4, Math.min(x, window.innerWidth - rect.width - 6)) + \'px\';\n    menu.style.top = Math.max(4, Math.min(y, window.innerHeight - rect.height - 6)) + \'px\';\n  }\n\n  function cellMenu(cell, x, y) {\n    const d = cell.dataset;\n    const row = parseInt(d.row, 10), ci = parseInt(d.cell, 10);\n    openMenu(x, y, [\n      {label: \'使用左边栏位（此元件）\', fn: () => sendEdit({action: \'use-left\', row: row, cell: ci, scope: \'cell\'}, row)},\n      {label: \'使用左边栏位（整行）\', fn: () => sendEdit({action: \'use-left\', row: row, scope: \'row\'}, row)},\n    ]);\n  }\n\n  function commentMenu(group, x, y) {\n    const row = parseInt(group.dataset.row, 10);\n    openMenu(x, y, [\n      {label: \'使用左边栏位（整行）\', fn: () => sendEdit({action: \'use-left\', row: row, scope: \'row\'}, row)},\n    ]);\n  }\n\n  function rowMenu(row, x, y) {\n    openMenu(x, y, [\n      {label: \'使用左边栏位（整行）\', fn: () => sendEdit({action: \'use-left\', row: row, scope: \'row\'}, row)},\n    ]);\n  }\n\n  document.querySelectorAll(\'.viewport\').forEach(v => {\n    v.addEventListener(\'click\', (event) => {\n      const el = event.target.closest(\'g.mlc-cell, g.mlc-comment-row\');\n      selectElement(el);\n    });\n  });\n\n  newViewport.addEventListener(\'contextmenu\', (event) => {\n    const cell = event.target.closest(\'g.mlc-cell\');\n    const comment = event.target.closest(\'g.mlc-comment-row\');\n    const rowHit = event.target.closest(\'.mlc-row-hit\');\n    if (!cell && !comment && !rowHit) return;\n    event.preventDefault();\n    if (cell) { selectElement(cell); cellMenu(cell, event.clientX, event.clientY); }\n    else if (comment) { selectElement(comment); commentMenu(comment, event.clientX, event.clientY); }\n    else rowMenu(parseInt(rowHit.dataset.row, 10), event.clientX, event.clientY);\n  });\n\n  newViewport.addEventListener(\'dblclick\', (event) => {\n    const cell = event.target.closest(\'g.mlc-cell\');\n    const comment = event.target.closest(\'g.mlc-comment-row\');\n    if (cell) { event.preventDefault(); selectElement(cell); openCellDialog(cell); }\n    else if (comment) { event.preventDefault(); selectElement(comment); openCommentDialog(comment); }\n  });\n\n  function paletteTypes(d) {\n    let opts = [];\n    try { opts = JSON.parse(d.typeoptions || \'[]\'); } catch (e) { opts = []; }\n    if (opts && !Array.isArray(opts)) opts = [opts];\n    return opts;\n  }\n  function modeShort(mode) {\n    if (mode === \'ConstValue\') return \'常数\';\n    if (mode === \'Register\') return \'寄存器\';\n    if (mode === \'PLCBits\') return \'位\';\n    if (mode === \'DeviceNameLead\') return \'设备\';\n    if (mode === \'Timer\') return \'定时器\';\n    if (mode === \'Counter\') return \'计数器\';\n    if (mode === \'String\') return \'字符串\';\n    return mode || \'\';\n  }\n  function paletteModeLabel(d) {\n    const bits = [];\n    if (d.group === \'Timer\') {\n      if (d.op2mode === \'ConstValue\') bits.push(\'常数\');\n      else if (d.op2mode === \'Register\') bits.push(\'寄存器\');\n    } else {\n      if (d.op1mode) bits.push(modeShort(d.op1mode));\n      if (d.op2mode) bits.push(modeShort(d.op2mode));\n    }\n    return bits.length ? \'（\' + bits.join(\' / \') + \'）\' : \'\';\n  }\n  function buildParts() {\n    const common = [\n      {key: \'line\', label: \'横线\', kind: \'line\'},\n      {key: \'vertical\', label: \'竖线\', kind: \'vertical\'},\n    ];\n    const other = [];\n    let contact = null, coil = null;\n    const timers = [], rest = [], seen = new Set();\n    newViewport.querySelectorAll(\'g.mlc-cell\').forEach(g => {\n      const d = g.dataset;\n      const group = d.group || \'\';\n      const opts = paletteTypes(d);\n      if (group === \'Contact\' && d.op1mode === \'PLCBits\' && !contact && opts.length) {\n        contact = {d: d, opts: opts};\n        return;\n      }\n      if (group === \'Coil\' && d.op1mode === \'PLCBits\' && !coil && opts.length) {\n        coil = {d: d, opts: opts};\n        return;\n      }\n      if (group === \'Timer\') {\n        const key = [group, d.title || \'\', d.op1mode || \'\', d.op2mode || \'\'].join(\'|\');\n        if (!seen.has(key)) {\n          seen.add(key);\n          timers.push({key: key, label: \'定时器 · \' + (d.title || \'\') + paletteModeLabel(d), group: group, title: d.title || \'\', sourceRow: parseInt(d.row, 10), sourceCell: parseInt(d.cell, 10)});\n        }\n        return;\n      }\n      if ([\'Function\',\'Axis\',\'Coord\',\'Tool\',\'Keyscan\',\'FileSys\',\'RS232\',\'External\'].includes(group)) {\n        const key = [group, d.title || \'\', d.op1mode || \'\', d.op2mode || \'\'].join(\'|\');\n        if (!seen.has(key)) {\n          seen.add(key);\n          const prefix = group === \'Function\' ? \'功能块 · \' : (group === \'Axis\' ? \'轴指令 · \' : \'\');\n          rest.push({key: key, label: prefix + (d.title || group) + paletteModeLabel(d), group: group, title: d.title || \'\', sourceRow: parseInt(d.row, 10), sourceCell: parseInt(d.cell, 10)});\n        }\n      }\n    });\n    if (contact) {\n      contact.opts.filter(o => String(o.op1Mode || \'\') === \'PLCBits\')\n        .sort((a, b) => String(a.label || \'\').indexOf(\'常开\') >= 0 ? -1 : (String(b.label || \'\').indexOf(\'常开\') >= 0 ? 1 : 0))\n        .forEach(o => common.push({key: \'contact:\' + o.opcode, label: o.label || \'触点\', kind: \'place\', group: \'Contact\', title: \'\', sourceRow: parseInt(contact.d.row, 10), sourceCell: parseInt(contact.d.cell, 10), typeOpcode: parseInt(o.opcode, 10)}));\n    }\n    if (coil) {\n      const normal = coil.opts.find(o => String(o.label || \'\').indexOf(\'普通\') >= 0) || coil.opts[0];\n      if (normal) common.push({key: \'coil:\' + normal.opcode, label: normal.label || \'普通线圈\', kind: \'place\', group: \'Coil\', title: \'\', sourceRow: parseInt(coil.d.row, 10), sourceCell: parseInt(coil.d.cell, 10), typeOpcode: parseInt(normal.opcode, 10)});\n      coil.opts.forEach(o => {\n        if (normal && parseInt(o.opcode, 10) === parseInt(normal.opcode, 10)) return;\n        other.push({key: \'coil:\' + o.opcode, label: o.label || \'线圈\', kind: \'place\', group: \'Coil\', title: \'\', sourceRow: parseInt(coil.d.row, 10), sourceCell: parseInt(coil.d.cell, 10), typeOpcode: parseInt(o.opcode, 10)});\n      });\n    }\n    const preferredTimer = timers.find(t => /\\.1 sec/.test(t.title) && /寄存器/.test(t.label)) || timers.find(t => /\\.1 sec/.test(t.title)) || timers[0];\n    if (preferredTimer) common.push(Object.assign({}, preferredTimer, {kind: \'place\'}));\n    timers.forEach(t => { if (t !== preferredTimer) other.push(Object.assign({}, t, {kind: \'place\'})); });\n    rest.forEach(r => other.push(Object.assign({}, r, {kind: \'place\'})));\n    return {common: common, other: other};\n  }\n  function setArmed(part) {\n    armedPart = part;\n    if (!partsBtn) return;\n    if (part) {\n      partsBtn.textContent = \'元件: \' + part.label + \' ▾\';\n      partsBtn.classList.add(\'armed\');\n      document.body.classList.add(\'ladview-armed\');\n    } else {\n      partsBtn.textContent = \'元件 ▾\';\n      partsBtn.classList.remove(\'armed\');\n      document.body.classList.remove(\'ladview-armed\');\n    }\n  }\n  function setEditMode(on) {\n    editMode = !!on;\n    if (!editMode) setArmed(null);\n    if (partsBtn) partsBtn.disabled = !editMode;\n    document.body.classList.toggle(\'ladview-edit-mode\', editMode);\n  }\n  function openPartsMenu() {\n    const parts = buildParts();\n    partsMenu.innerHTML = \'\';\n    function addButton(part) {\n      const b = document.createElement(\'button\');\n      b.type = \'button\';\n      b.textContent = part.label;\n      b.addEventListener(\'click\', (ev) => {\n        ev.stopPropagation();\n        partsMenu.hidden = true;\n        setArmed(part);\n      });\n      partsMenu.appendChild(b);\n    }\n    function addHeading(text) {\n      const d = document.createElement(\'div\');\n      d.className = \'ladview-menu-heading\';\n      d.textContent = text;\n      partsMenu.appendChild(d);\n    }\n    addHeading(\'常用元件\');\n    parts.common.forEach(addButton);\n    if (parts.other.length) {\n      partsMenu.appendChild(document.createElement(\'hr\'));\n      addHeading(\'其他元件\');\n      parts.other.forEach(addButton);\n    }\n    partsMenu.hidden = false;\n    const r = partsBtn.getBoundingClientRect();\n    const mr = partsMenu.getBoundingClientRect();\n    partsMenu.style.left = Math.max(4, Math.min(r.left, window.innerWidth - mr.width - 6)) + \'px\';\n    partsMenu.style.top = (r.bottom + 4) + \'px\';\n    if (mr.bottom + r.bottom + 4 > window.innerHeight) {\n      partsMenu.style.top = Math.max(4, window.innerHeight - mr.height - 6) + \'px\';\n    }\n  }\n  function placeArmedOn(cell) {\n    const part = armedPart;\n    if (!part) return;\n    const d = cell.dataset;\n    const row = parseInt(d.row, 10), ci = parseInt(d.cell, 10);\n    let edit = null;\n    if (part.kind === \'line\') {\n      edit = {action: \'add-line\', row: row, cell: ci};\n    } else if (part.kind === \'vertical\') {\n      edit = {action: \'vertical\', row: row, cell: ci, up: true, down: true};\n    } else {\n      edit = {action: \'place\', row: row, cell: ci, sourceRow: part.sourceRow, sourceCell: part.sourceCell};\n      if (part.typeOpcode !== undefined) edit.typeOpcode = part.typeOpcode;\n      const srcG = findCell(part.sourceRow, part.sourceCell);\n      if (srcG) {\n        const src = cellState(srcG);\n        let op1mode = src.op1mode, op2mode = src.op2mode;\n        if (part.typeOpcode !== undefined) {\n          const opt = (src.typeOptions || []).find(o => parseInt(o.opcode, 10) === parseInt(part.typeOpcode, 10));\n          if (opt) { op1mode = opt.op1Mode || op1mode; op2mode = opt.op2Mode || op2mode; }\n        }\n        edit.operand = defaultOperand(op1mode, src.operand);\n        if (src.bi || src.images.length >= 2) edit.operand2 = defaultOperand(op2mode, src.operand2);\n      }\n    }\n    sendEdit(edit, row);\n    setArmed(null);\n    selectElement(cell);\n  }\n\n  if (editModeToggle) {\n    editModeToggle.addEventListener(\'change\', () => setEditMode(editModeToggle.checked));\n  }\n  if (partsBtn) {\n    partsBtn.addEventListener(\'click\', (event) => {\n      if (!editMode) return;\n      event.stopPropagation();\n      if (!partsMenu.hidden) { partsMenu.hidden = true; return; }\n      openPartsMenu();\n    });\n  }\n  document.addEventListener(\'click\', (event) => {\n    if (partsMenu && !partsMenu.hidden && !partsMenu.contains(event.target) && event.target !== partsBtn) {\n      partsMenu.hidden = true;\n    }\n  });\n  newViewport.addEventListener(\'click\', (event) => {\n    if (!editMode || !armedPart) return;\n    const cell = event.target.closest(\'g.mlc-cell\');\n    if (!cell) return;\n    event.preventDefault();\n    event.stopPropagation();\n    placeArmedOn(cell);\n  }, true);\n  document.addEventListener(\'keydown\', (event) => {\n    if (event.key !== \'Delete\') return;\n    const t = event.target;\n    if (t && (t.closest(\'input, textarea, select\') || t.closest(\'#ladview-dialog\'))) return;\n    if (!selected || !newViewport.contains(selected) || !selected.matches(\'g.mlc-cell\')) return;\n    event.preventDefault();\n    const d = selected.dataset;\n    sendEdit({action: \'delete\', row: parseInt(d.row, 10), cell: parseInt(d.cell, 10)}, parseInt(d.row, 10));\n  });\n  setEditMode(false);\n\n  window.ladviewScrollToRow = function(row) {\n    const g = newViewport.querySelector(\'g.mlc-cell[data-row="\' + row + \'"], g.mlc-comment-row[data-row="\' + row + \'"]\');\n    if (!g) return false;\n    const r = g.getBoundingClientRect();\n    const vr = newViewport.getBoundingClientRect();\n    newViewport.scrollTop += r.top - vr.top - 90;\n    return true;\n  };\n})();\n</script>\n'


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
    can_edit = is_diff and theme == "mlcedit" and svg_new is not None
    edit_css = EDIT_CSS if can_edit else ""
    edit_controls = EDIT_CONTROLS if can_edit else ""
    edit_markup = EDIT_MARKUP if can_edit else ""
    edit_script = EDIT_SCRIPT if can_edit else ""
    changes_html = ""
    summary = ""
    legend = ""
    sidebar_title = "变更"
    sync_control = ""

    if is_diff and old_layout is not None and new_layout is not None:
        changes_html = "\n".join(
            _change_html(c, i, old_layout, new_layout, row_base) for i, c in enumerate(group_changes(diff.changes))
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
  --mod-bg: #fff4dc;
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
{edit_css}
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
    {edit_controls}
  </div>
  {warn_html}
</header>
<main>
  {sidebar}
  <section class="workspace">
    {panes}
  </section>
</main>
{edit_markup}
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
{edit_script}
</body>
</html>
"""


def build_error_html(title: str, message: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:"Segoe UI","Microsoft YaHei",sans-serif;background:#eef2f7;color:#1e293b;padding:32px}}pre{{background:#fff;border:1px solid #dbe3ee;border-radius:8px;padding:16px;white-space:pre-wrap;line-height:1.5}}{theme_css}
</style>
</head><body><h1>{escape(title)}</h1><pre>{escape(message)}</pre></body></html>"""
