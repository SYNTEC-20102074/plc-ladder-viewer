"""Raw V10/MLCEdit ladder model and renderer.

The V12 XML conversion (plcswitch) is useful for semantic labels, but its
geometry is not the geometry MLCEdit displays.  MLCEdit itself loads the raw
40-byte .lad rows through LadDLL/MLCEdit.exe and draws ten 60x50 cells per row.
This module asks MLCEdit for that exact model (via tools/mlc_model.ps1, using
32-bit Windows PowerShell because the MLCEdit assembly is x86), then renders and
diffs those rows.  It is the data source for the MLCEdit theme for .lad inputs.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from xml.sax.saxutils import quoteattr

from .diffing import Change, DiffStats
from .mlc_render import (
    COL_W, GUTTER, MARGIN_RIGHT, ROW_H, SECTION_HEADER_H, TOP_PAD,
    STYLE, _comment_text, _fit_text, _fmt, _image_defs,
)
from .render import SectionLayout, SvgLayout

SECTION_KEY = "MLCEdit"
SECTION_TITLE = "MLCEdit 全程序"
HELPER = Path(__file__).resolve().parent.parent / "tools" / "mlc_model.ps1"
X86_POWERSHELL = Path(r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe")


@dataclass
class RawModel:
    source: str
    rows: List[dict] = field(default_factory=list)

    @property
    def line_count(self) -> int:
        return len(self.rows)


@dataclass
class RawDiff:
    old: RawModel
    new: RawModel
    changes: List[Change] = field(default_factory=list)
    stats: DiffStats = field(default_factory=DiffStats)
    old_row_status: Dict[int, str] = field(default_factory=dict)
    new_row_status: Dict[int, str] = field(default_factory=dict)
    old_cell_status: Dict[Tuple[int, int], str] = field(default_factory=dict)
    new_cell_status: Dict[Tuple[int, int], str] = field(default_factory=dict)
    display_rows: List[Tuple[Optional[int], Optional[int]]] = field(default_factory=list)
    old_display: Dict[int, int] = field(default_factory=dict)
    new_display: Dict[int, int] = field(default_factory=dict)


def find_mlcedit_dir(cfg: dict | None = None) -> Optional[Path]:
    cfg = cfg or {}
    candidates: List[Path] = []
    if cfg.get("mlcedit_dir"):
        candidates.append(Path(str(cfg["mlcedit_dir"])))
    env = os.environ.get("MLCEDIT_DIR")
    if env:
        candidates.append(Path(env))
    desktop = Path.home() / "Desktop" / "SyntecTool"
    if desktop.exists():
        candidates.extend(p / "LadEditor" for p in desktop.glob("LadEditor_*"))
    for p in candidates:
        try:
            if (p / "MLCEdit.exe").exists():
                return p
        except OSError:
            continue
    return None


def _cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "LadViewer" / "cache" / "mlcmodels"


def _cache_key(lad: Path, mlcdir: Path) -> str:
    h = hashlib.sha256()
    h.update(lad.read_bytes())
    try:
        h.update(HELPER.read_bytes())
    except OSError:
        pass
    h.update(str(mlcdir).encode("utf-8", "replace"))
    exe = mlcdir / "MLCEdit.exe"
    try:
        st = exe.stat()
        h.update(f"{st.st_size}:{st.st_mtime_ns}".encode())
    except OSError:
        pass
    return h.hexdigest()


def load_raw_model(lad_path: str | Path, mlcdir: str | Path | None = None,
                   cfg: dict | None = None, cache: bool = True, timeout: int = 180) -> RawModel:
    lad = Path(lad_path).resolve()
    mlc = Path(mlcdir).resolve() if mlcdir else find_mlcedit_dir(cfg)
    if mlc is None:
        raise RuntimeError(
            "未找到 MLCEdit。请在 ladview.config.json 中设置 mlcedit_dir 指向包含 MLCEdit.exe 的目录。"
        )
    if not (mlc / "MLCEdit.exe").exists():
        raise RuntimeError(f"MLCEdit.exe 不存在：{mlc}")
    if not X86_POWERSHELL.exists():
        raise RuntimeError(f"找不到 32 位 Windows PowerShell：{X86_POWERSHELL}")
    cache_path = None
    if cache:
        d = _cache_dir()
        d.mkdir(parents=True, exist_ok=True)
        cache_path = d / (_cache_key(lad, mlc) + ".json")
        if cache_path.exists():
            try:
                return RawModel(source=str(lad), rows=_read_rows(cache_path))
            except Exception:
                try:
                    cache_path.unlink()
                except OSError:
                    pass
    helper_lad = None
    try:
        # MLCEdit's mainForm opens the .lad for read/write.  TortoiseGit and
        # git difftool pass a read-only base file, which makes MLCEdit throw
        # UnauthorizedAccessException.  Always give MLCEdit a writable copy in
        # the same directory so the surrounding project resources/comments are
        # still discoverable by the existing path logic.
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix=lad.stem + "-ladview-", suffix=".lad", dir=str(lad.parent)
            )
            os.close(fd)
            helper_lad = Path(tmp_name)
        except OSError:
            fd, tmp_name = tempfile.mkstemp(prefix="ladview-", suffix=".lad")
            os.close(fd)
            helper_lad = Path(tmp_name)
        shutil.copyfile(lad, helper_lad)
        try:
            os.chmod(helper_lad, stat.S_IREAD | stat.S_IWRITE)
        except OSError:
            pass
        with tempfile.TemporaryDirectory(prefix="ladview-mlc-") as td:
            out = Path(td) / "model.json"
            cmd = [
                str(X86_POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(HELPER), "-MlcDoc", str(mlc),
                "-LadFile", str(helper_lad), "-OutJson", str(out),
            ]
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                                  creationflags=flags)
            if proc.returncode != 0 or not out.exists():
                raise RuntimeError(
                    "MLCEdit 读取失败：" + (proc.stderr or proc.stdout or "unknown error").strip()
                )
            rows = _read_rows(out)
    finally:
        if helper_lad is not None:
            try:
                helper_lad.unlink()
            except OSError:
                pass
    if cache_path is not None:
        try:
            cache_path.write_text(
                json.dumps({"rows": rows}, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
        except OSError:
            pass
    return RawModel(source=str(lad), rows=rows)


def apply_raw_patches(lad_path: str | Path, patches: Sequence[dict],
                      mlcdir: str | Path | None = None, cfg: dict | None = None) -> None:
    """Load the .lad in MLCEdit, apply byte/row/comment patches, and save it."""
    lad = Path(lad_path).resolve()
    mlc = Path(mlcdir).resolve() if mlcdir else find_mlcedit_dir(cfg)
    if mlc is None:
        raise RuntimeError("未找到 MLCEdit。请配置 mlcedit_dir。")
    if not X86_POWERSHELL.exists():
        raise RuntimeError(f"找不到 32 位 Windows PowerShell：{X86_POWERSHELL}")
    with tempfile.TemporaryDirectory(prefix="ladview-edit-") as td:
        apply_path = Path(td) / "apply.json"
        out = Path(td) / "model.json"
        apply_path.write_text(
            json.dumps({"patches": list(patches)}, ensure_ascii=False),
            encoding="utf-8",
        )
        cmd = [
            str(X86_POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(HELPER), "-MlcDoc", str(mlc),
            "-LadFile", str(lad), "-OutJson", str(out),
            "-ApplyJson", str(apply_path),
        ]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                              creationflags=flags)
        if proc.returncode != 0:
            raise RuntimeError(
                "MLCEdit 保存失败：" + (proc.stderr or proc.stdout or "unknown error").strip()
            )


def _read_rows(path: Path) -> List[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = data.get("rows", [])
    for row in rows:
        for cell in row.get("cells", []):
            imgs = cell.get("images")
            if imgs is None:
                imgs = []
            elif isinstance(imgs, int):
                imgs = [imgs]
            cell["images"] = [str(x) for x in imgs]
            opts = cell.get("typeOptions")
            if isinstance(opts, dict):
                cell["typeOptions"] = [opts]
            elif opts is None:
                cell["typeOptions"] = []
    return rows


def _cell_signature(c: Optional[dict]) -> Tuple:
    if c is None:
        return ("",)
    return (
        c.get("index"), c.get("group"), c.get("opcode"), tuple(c.get("images") or []),
        c.get("title", ""), c.get("operand", ""), c.get("operand2", ""),
        c.get("connect", 0), c.get("shortComment", ""), c.get("shortComment2", ""),
    )


def _row_signature(row: dict) -> Tuple:
    if row.get("isComment"):
        return ("comment", row.get("comment", ""))
    return ("row", tuple(_cell_signature(c) for c in row.get("cells", [])))


def _row_summary(row: dict) -> str:
    if row.get("isComment"):
        c = str(row.get("comment", ""))
        return c if c.startswith("{") and c.endswith("}") else "{" + c + "}"
    parts = []
    for c in row.get("cells", []):
        if c.get("group") in ("Null", "HorizontalLink"):
            continue
        if c.get("group") == "Function" or c.get("group") == "Timer" or c.get("group") == "Counter":
            p = c.get("title", "")
            ops = " ".join(x for x in (c.get("operand", ""), c.get("operand2", "")) if x)
            parts.append((p + " " + ops).strip())
        elif c.get("group") == "Flow":
            parts.append(c.get("title", ""))
        elif c.get("operand"):
            parts.append(c.get("operand", ""))
    return " | ".join(parts)


def _cell_desc(c: dict) -> str:
    if c.get("group") in ("Function", "Timer", "Counter"):
        return " ".join(x for x in (c.get("title", ""), c.get("operand", ""), c.get("operand2", "")) if x)
    if c.get("group") == "Flow":
        return c.get("title", "")
    if c.get("operand"):
        return c.get("operand", "")
    return ""


def _cell_map(row: dict) -> Dict[int, dict]:
    return {int(c.get("index", 0)): c for c in row.get("cells", [])}


def diff_raw_models(old: RawModel, new: RawModel) -> RawDiff:
    result = RawDiff(old=old, new=new)
    a = [_row_signature(r) for r in old.rows]
    b = [_row_signature(r) for r in new.rows]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    block_id = 0
    display: List[Tuple[Optional[int], Optional[int]]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                display.append((i1 + k, j1 + k))
            continue
        block_id += 1
        if tag == "replace":
            n = min(i2 - i1, j2 - j1)
            for k in range(n):
                oi, ni = i1 + k, j1 + k
                display.append((oi, ni))
                orow, nrow = old.rows[oi], new.rows[ni]
                result.old_row_status[oi] = "mod"
                result.new_row_status[ni] = "mod"
                result.stats.modified_rows += 1
                result.changes.append(Change(
                    section_key=SECTION_KEY, section_title=SECTION_TITLE,
                    kind="row", status="mod", old_y=oi, new_y=ni,
                    details=[f"{_row_summary(orow)} → {_row_summary(nrow)}"], block=block_id,
                ))
                oc, nc = _cell_map(orow), _cell_map(nrow)
                for idx in sorted(set(oc) | set(nc)):
                    ocell, ncell = oc.get(idx), nc.get(idx)
                    if _cell_signature(ocell) == _cell_signature(ncell):
                        continue
                    result.old_cell_status[(oi, idx)] = "mod"
                    result.new_cell_status[(ni, idx)] = "mod"
                    result.stats.modified_objects += 1
            for oi in range(i1 + n, i2):
                display.append((oi, None))
                result.old_row_status[oi] = "del"
                result.stats.removed_rows += 1
                result.changes.append(Change(
                    section_key=SECTION_KEY, section_title=SECTION_TITLE,
                    kind="row", status="del", old_y=oi,
                    details=[_row_summary(old.rows[oi])], block=block_id,
                ))
            for ni in range(j1 + n, j2):
                display.append((None, ni))
                result.new_row_status[ni] = "add"
                result.stats.added_rows += 1
                result.changes.append(Change(
                    section_key=SECTION_KEY, section_title=SECTION_TITLE,
                    kind="row", status="add", new_y=ni,
                    details=[_row_summary(new.rows[ni])], block=block_id,
                ))
        elif tag == "delete":
            for oi in range(i1, i2):
                display.append((oi, None))
                result.old_row_status[oi] = "del"
                result.stats.removed_rows += 1
                result.changes.append(Change(
                    section_key=SECTION_KEY, section_title=SECTION_TITLE,
                    kind="row", status="del", old_y=oi,
                    details=[_row_summary(old.rows[oi])], block=block_id,
                ))
        elif tag == "insert":
            for ni in range(j1, j2):
                display.append((None, ni))
                result.new_row_status[ni] = "add"
                result.stats.added_rows += 1
                result.changes.append(Change(
                    section_key=SECTION_KEY, section_title=SECTION_TITLE,
                    kind="row", status="add", new_y=ni,
                    details=[_row_summary(new.rows[ni])], block=block_id,
                ))
    result.display_rows = display
    for pos, (oi, ni) in enumerate(display):
        if oi is not None:
            result.old_display[oi] = pos
        if ni is not None:
            result.new_display[ni] = pos
    for ch in result.changes:
        if ch.old_y is not None:
            ch.old_display_y = result.old_display.get(ch.old_y)
        if ch.new_y is not None:
            ch.new_display_y = result.new_display.get(ch.new_y)
        if ch.old_display_y is None and ch.new_display_y is not None:
            ch.old_display_y = ch.new_display_y
        if ch.new_display_y is None and ch.old_display_y is not None:
            ch.new_display_y = ch.old_display_y
    return result


def _cell_tooltip(c: dict) -> str:
    group = c.get("group", "")
    if group in ("Contact", "Coil"):
        return str(c.get("operand", ""))
    if group in ("Function", "Timer", "Counter", "Axis", "Coord", "Tool",
                 "Keyscan", "FileSys", "RS232", "External", "Flow"):
        bits = [str(c.get("title", ""))]
        if c.get("operand"):
            bits.append(str(c.get("operand")))
        if c.get("operand2"):
            bits.append(str(c.get("operand2")))
        return " ".join(x for x in bits if x)
    if group == "HorizontalLink":
        return "水平连接线"
    return "空单元格"


class RawSvgRenderer:
    def __init__(self, model: RawModel, diff: Optional[RawDiff] = None,
                 side: Optional[str] = None):
        self.model = model
        self.diff = diff
        self.side = side
        self.parts: List[str] = []
        self.width = GUTTER + 10 * COL_W + MARGIN_RIGHT
        self.header_top = TOP_PAD
        self.rows_top = TOP_PAD + SECTION_HEADER_H + 3
        self.display_rows = (
            list(diff.display_rows) if diff is not None and diff.display_rows
            else [(i, i) for i in range(model.line_count)]
        )
        self.rows_count = len(self.display_rows)
        self.height = self.rows_top + max(1, self.rows_count) * ROW_H + 4
        self.layout = SvgLayout(self.width, self.height, {
            SECTION_KEY: SectionLayout(
                key=SECTION_KEY, header_top=self.header_top, rows_top=self.rows_top,
                rows=max(1, self.rows_count), min_y=0, max_y=max(0, self.rows_count - 1),
                row_h=ROW_H,
            )
        })

    def _append(self, s: str) -> None:
        self.parts.append(s)

    def _sy(self, i: int) -> float:
        return self.rows_top + i * ROW_H

    def _status(self, i: int) -> Optional[str]:
        if self.diff is None:
            return None
        m = self.diff.old_row_status if self.side == "old" else self.diff.new_row_status
        return m.get(i) if m else None

    def _cell_status(self, i: int, j: int) -> Optional[str]:
        if self.diff is None:
            return None
        m = self.diff.old_cell_status if self.side == "old" else self.diff.new_cell_status
        return m.get((i, j)) if m else None

    def _text(self, cls: str, x: float, y: float, text: str, *,
              max_width: Optional[float] = None, max_chars: Optional[int] = None) -> None:
        if text is None or text == "":
            return
        shown = _fit_text(str(text), max_width=max_width, max_chars=max_chars)
        full = str(text)
        if shown != full:
            self._append(
                f'<g><title>{escape(full)}</title><text class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}">'
                f'{escape(shown)}</text></g>'
            )
        else:
            self._append(f'<text class="{cls}" x="{_fmt(x)}" y="{_fmt(y)}">{escape(shown)}</text>')

    def _line(self, x: float, y1: float, y2: float) -> None:
        self._append(
            f'<line class="mlc-wire" x1="{_fmt(x)}" y1="{_fmt(y1)}" '
            f'x2="{_fmt(x)}" y2="{_fmt(y2)}" />'
        )

    def _render_row(self, display_i: int, model_i: Optional[int], row: Optional[dict]) -> None:
        top = self._sy(display_i)
        if row is None:
            self._append(
                f'<rect class="mlc-filler" x="0" y="{_fmt(top)}" width="{_fmt(self.width)}" '
                f'height="{_fmt(ROW_H)}" />'
            )
            return
        st = self._status(model_i)
        if st:
            band_cls = "mlc-band " + st
            self._append(
                f'<rect class="{band_cls}" x="0" y="{_fmt(top)}" width="{_fmt(self.width)}" '
                f'height="{_fmt(ROW_H)}" />'
            )
        row_num = model_i + 1
        ncls = "mlc-rownum" + (f" {st}" if st else "")
        self._text(ncls, 3, top + 29.5, str(row_num), max_width=GUTTER - 10)
        # Full-row transparent hit target: right-clicking a row background (not
        # just a component) still offers "use the left row".
        self._append(
            f'<rect class="mlc-row-hit" data-row="{model_i}" data-display-row="{display_i}" x="0" y="{_fmt(top)}" '
            f'width="{_fmt(self.width)}" height="{_fmt(ROW_H)}" />'
        )
        if row.get("isComment"):
            txt = _comment_text(str(row.get("comment", "")))
            comment = str(row.get("comment", ""))
            cls = "mlc-comment-row" + (f" {st}" if st else "")
            self._append(
                f'<g class="{cls}" data-row="{model_i}" data-display-row="{display_i}" data-kind="comment" data-comment={quoteattr(comment)} '
                f'data-status={quoteattr(st or "")} data-x="{_fmt(GUTTER + 5)}" data-y="{_fmt(top + 18)}">'
            )
            self._text("mlc-comment", GUTTER + 5, top + 28.5, txt)
            self._append(
                f'<rect class="mlc-comment-hit" x="{_fmt(GUTTER)}" y="{_fmt(top)}" '
                f'width="600" height="{_fmt(ROW_H)}" />'
            )
            self._append('</g>')
            return
        for c in row.get("cells", []):
            idx = int(c.get("index", 0))
            x = GUTTER + idx * COL_W
            images = c.get("images") or []
            cst = self._cell_status(model_i, idx)
            span = max(1, len(images))
            group = c.get("group", "")
            bi = bool(c.get("biCell"))
            type_options = c.get("typeOptions") or []
            if isinstance(type_options, dict):
                type_options = [type_options]
            data = {
                "row": model_i, "display-row": display_i, "cell": idx, "kind": "cell", "group": group,
                "bi": "1" if bi else "0", "x": _fmt(x), "y": _fmt(top),
                "w": _fmt(span * COL_W), "images": ",".join(str(x) for x in images),
                "operand": c.get("operand", ""), "operand2": c.get("operand2", ""),
                "title": c.get("title", ""), "connect": int(c.get("connect", 0)),
                "opcode": int(c.get("opcode", 0)), "nfunc": int(c.get("nFunc", 0)),
                "op1mode": c.get("op1Mode", ""), "op2mode": c.get("op2Mode", ""),
                "byteshex": c.get("bytesHex", ""), "shortcomment": c.get("shortComment", ""),
                "shortcomment2": c.get("shortComment2", ""),
                "typeoptions": json.dumps(type_options, ensure_ascii=False),
                "status": cst or "",
            }
            attrs = " ".join(f"data-{k}={quoteattr(str(v))}" for k, v in data.items())
            cell_class = "mlc-cell" + (f" {cst}" if cst else "")
            self._append(f'<g class="{cell_class}" {attrs}>')
            self._append(f'<title>{escape(_cell_tooltip(c))}</title>')
            if cst:
                self._append(
                    f'<rect class="mlc-cell-bg {cst}" x="{_fmt(x)}" y="{_fmt(top)}" '
                    f'width="{_fmt(span * COL_W)}" height="{_fmt(ROW_H)}" />'
                )
            for k, image in enumerate(images):
                self._append(f'<use href="#mlc-{escape(str(image))}" x="{_fmt(x + k * COL_W)}" y="{_fmt(top)}" />')
            conn = int(c.get("connect", 0))
            if conn & 4:
                self._line(x + 1, top, top + ROW_H / 2)
            if conn & 8:
                self._line(x + 1, top + ROW_H / 2, top + ROW_H)
            if group in ("Contact", "Coil"):
                operand = c.get("operand", "")
                self._text("mlc-label", x + 7, top + 46.5, operand, max_width=COL_W - 9, max_chars=16)
                short = c.get("shortComment", "")
                self._text("mlc-label", x + 2, top + 12.5, short, max_width=COL_W - 4, max_chars=14)
            elif group in ("Function", "Timer", "Counter", "Axis", "Coord", "Tool",
                           "Keyscan", "FileSys", "RS232", "External"):
                title = str(c.get("title", "") or "")
                for line_no, word in enumerate(title.split() or ([title] if title else [])):
                    self._text(
                        "mlc-func-title", x + 10, top + 16.5 + 13.0 * line_no,
                        word, max_width=COL_W - 14, max_chars=14,
                    )
                self._text("mlc-func-op", x + 57, top + 14.5, c.get("operand", ""),
                           max_width=3 * COL_W - 61, max_chars=24)
                self._text("mlc-func-op", x + 57, top + 28.5, c.get("operand2", ""),
                           max_width=3 * COL_W - 61, max_chars=24)
            elif group == "Flow":
                title = c.get("title", "")
                self._text("mlc-func-title", x + 32, top + 28.5, title,
                           max_width=COL_W - 35, max_chars=16)
            if cst:
                self._append(
                    f'<rect class="mlc-outline {cst}" x="{_fmt(x + 1)}" y="{_fmt(top + 1)}" '
                    f'width="{_fmt(span * COL_W - 2)}" height="{_fmt(ROW_H - 2)}" />'
                )
            self._append(
                f'<rect class="mlc-cell-hit" x="{_fmt(x)}" y="{_fmt(top)}" '
                f'width="{_fmt(span * COL_W)}" height="{_fmt(ROW_H)}" />'
            )
            self._append('</g>')


    def render(self) -> Tuple[str, SvgLayout]:
        self._append(f'<rect class="mlc-header" x="0" y="{_fmt(self.header_top)}" width="{_fmt(self.width)}" height="{_fmt(SECTION_HEADER_H)}" />')
        self._append(
            f'<text class="mlc-header-title" x="7" y="{_fmt(self.header_top + 19)}">'
            f'{escape(SECTION_TITLE)}</text>'
        )
        rows = self.rows_count
        self._append(
            f'<text class="mlc-header-meta" x="{_fmt(self.width - 9)}" '
            f'y="{_fmt(self.header_top + 19)}">{len(self.model.rows)} lines · MLCEdit raw cells</text>'
        )
        for display_i, (oi, ni) in enumerate(self.display_rows):
            model_i = oi if self.side == "old" else (ni if self.side == "new" else oi)
            row = self.model.rows[model_i] if model_i is not None else None
            self._render_row(display_i, model_i, row)
        # MLCEdit draws the power/ground rails after all cells, at x=1 and
        # x=10*cellWidth-1 inside the ladder area.  They must be appended
        # after the row bands or added/modified bands hide them.
        self._append(
            f'<line class="mlc-rail" x1="{_fmt(GUTTER + 1)}" y1="{_fmt(self.rows_top)}" '
            f'x2="{_fmt(GUTTER + 1)}" y2="{_fmt(self.rows_top + rows * ROW_H)}" />'
        )
        self._append(
            f'<line class="mlc-rail" x1="{_fmt(GUTTER + 10 * COL_W - 1)}" y1="{_fmt(self.rows_top)}" '
            f'x2="{_fmt(GUTTER + 10 * COL_W - 1)}" y2="{_fmt(self.rows_top + rows * ROW_H)}" />'
        )
        body = "\n".join(self.parts)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{_fmt(self.width)}" '
            f'height="{_fmt(self.height)}" viewBox="0 0 {_fmt(self.width)} {_fmt(self.height)}" '
            f'role="img" aria-label="PLC ladder diagram (MLCEdit raw)" '
            f'class="ladder-svg mlcedit-svg">\n'
            f"<style>{STYLE}</style>\n"
            f"{_image_defs()}\n"
            f"{body}\n</svg>"
        )
        return svg, self.layout


def render_raw(model: RawModel, diff: Optional[RawDiff] = None,
               side: Optional[str] = None) -> Tuple[str, SvgLayout]:
    return RawSvgRenderer(model, diff=diff, side=side).render()


class _RawViewSection:
    def __init__(self, model: RawModel):
        self.key = SECTION_KEY
        self.title = SECTION_TITLE
        self.objects = [r for r in model.rows if not r.get("isComment")]
        self.min_y = 0
        self.max_y = max(0, model.line_count - 1)


class RawViewProject:
    def __init__(self, model: RawModel):
        self.sections = [_RawViewSection(model)]
