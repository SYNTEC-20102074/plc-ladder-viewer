"""Apply simple raw .lad edits and encode PLC operand text.

The editing UI works in MLCEdit model row/cell coordinates.  This module turns
those edits into byte patches, then asks MLCEdit (through the same helper) to
save the file.  Only operand text, contact/coil type, row comments, deletion,
horizontal/vertical lines and "use left" are supported; instruction types are
not changed.
"""
from __future__ import annotations

import copy
import difflib
import json
import re
import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .raw import RawModel, _row_signature


class EditError(ValueError):
    pass


def _u16(v: int) -> bytes:
    v &= 0xFFFF
    return bytes((v & 0xFF, (v >> 8) & 0xFF))


def encode_operand(mode: str, group: str, text: str, current: str = "") -> bytes:
    """Encode MLCEdit's printed operand string back to its two argument bytes."""
    text = (text or "").strip()
    if not text:
        return b"\x00\x00"
    if mode == "PLCBits":
        m = re.fullmatch(r"([IOCSA])(\d+)", text, re.I)
        if m:
            type_code = {"I": 0, "O": 1, "C": 2, "S": 3, "A": 4}[m.group(1).upper()]
            addr = int(m.group(2))
            if addr < 0 or addr > 0x1FF:
                raise EditError(f"位元件地址超出范围: {text}")
            return _u16((type_code << 9) | addr)
        m = re.fullmatch(r"R(\d+)\.(\d+)", text, re.I)
        if m:
            r = int(m.group(1)); bit = int(m.group(2))
            if r < 0 or r >= 640 or bit < 0 or bit > 31:
                raise EditError(f"R 位地址超出范围: {text}")
            num4 = r // 128 + 1
            num3 = ((r % 128) << 5) | bit
            return _u16((num4 << 12) | num3)
        raise EditError(f"PLC 位元件格式不支持: {text}")
    if mode == "Register":
        m = re.fullmatch(r"@?R(\d+)", text, re.I)
        if not m:
            raise EditError(f"寄存器格式不支持: {text}")
        addr = int(m.group(1))
        if addr < 0 or addr > 0xFFFF:
            raise EditError(f"寄存器地址超出范围: {text}")
        return _u16(addr)
    if mode == "ConstValue":
        m = re.fullmatch(r"#(-?\d+)", text)
        if not m:
            raise EditError(f"常数格式不支持: {text}")
        value = int(m.group(1))
        if value < -32768 or value > 32767:
            raise EditError(f"常数超出 16 位范围: {text}")
        return _u16(value)
    if mode == "Timer":
        m = re.fullmatch(r"TM(\d+)", text, re.I)
        if not m:
            raise EditError(f"定时器格式不支持: {text}")
        return _u16(int(m.group(1)))
    if mode == "Counter":
        m = re.fullmatch(r"CT(\d+)", text, re.I)
        if not m:
            raise EditError(f"计数器格式不支持: {text}")
        return _u16(int(m.group(1)))
    if mode == "DeviceNameLead":
        m = re.fullmatch(r"([A-Za-z]+)(\d+)", text)
        if not m:
            raise EditError(f"设备名格式不支持: {text}")
        if current:
            cur_prefix = re.match(r"([A-Za-z]+)", current)
            if cur_prefix and cur_prefix.group(1).upper() != m.group(1).upper():
                raise EditError(f"设备名前缀应保持为 {cur_prefix.group(1)}: {text}")
        return _u16(int(m.group(2)))
    if mode == "String":
        raise EditError("字符串操作数暂不支持在查看器里修改")
    if mode in ("Null", ""):
        raise EditError("该元件没有可编辑的操作数")
    raise EditError(f"不支持的操作数类型: {mode}")


def default_operand(mode: str, current: str = "") -> str:
    if mode == "Timer":
        return "TM0"
    if mode == "Counter":
        return "CT0"
    if mode == "ConstValue":
        return "#0"
    if mode == "Register":
        return "R0"
    if mode == "PLCBits":
        return "A0"
    if mode == "DeviceNameLead":
        m = re.match(r"[A-Za-z]+", current or "")
        return (m.group(0) if m else "") + "0"
    return ""


def _cell_at(row: dict, cell_index: int) -> Optional[dict]:
    for c in row.get("cells", []):
        if int(c.get("index", -1)) == cell_index:
            return c
    return None


def _row_map(old: RawModel, new: RawModel) -> Dict[int, int]:
    a = [_row_signature(r) for r in old.rows]
    b = [_row_signature(r) for r in new.rows]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out: Dict[int, int] = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                out[j1 + k] = i1 + k
        elif tag == "replace":
            for k in range(min(i2 - i1, j2 - j1)):
                out[j1 + k] = i1 + k
    return out


def _rows_for_patches(patches: List[dict]) -> List[dict]:
    return patches


def apply_edits(*, old_path: str | Path, new_path: str | Path, edits: Sequence[dict],
                cfg: dict | None = None) -> dict:
    """Apply edits to new_path.  Returns a small JSON-serializable result."""
    from .raw import apply_raw_patches, load_raw_model

    new_path = Path(new_path).resolve()
    old_path = Path(old_path).resolve()
    old = load_raw_model(old_path, cfg=cfg)
    new = load_raw_model(new_path, cfg=cfg)
    row_map = _row_map(old, new)
    rows = copy.deepcopy(new.rows)
    patches: List[dict] = []
    used = 0

    for edit in edits or []:
        action = str(edit.get("action") or "")
        ri = int(edit.get("row", -1))
        if ri < 0 or ri >= len(rows):
            raise EditError(f"行号无效: {ri + 1}")
        row = rows[ri]
        if action == "row-edit":
            if not row.get("isComment"):
                raise EditError("只能对单独注释行修改注释")
            row["comment"] = str(edit.get("comment", ""))
            patches.append({"row": ri, "comment": row["comment"]})
            used += 1
            continue
        if action == "use-left" and str(edit.get("scope") or "cell") == "row":
            oi = row_map.get(ri)
            if oi is None:
                raise EditError("这一行右侧是新增行，左侧没有可用的对应内容")
            orow = old.rows[oi]
            patches.append({"row": ri, "rowHex": orow.get("bytesHex", "")})
            if row.get("isComment") or orow.get("isComment"):
                patches.append({"row": ri, "comment": orow.get("comment", "")})
            used += 1
            continue
        cell_index = int(edit.get("cell", -1))
        cell = _cell_at(row, cell_index)
        if cell is None:
            raise EditError(f"单元格不存在: 行 {ri + 1} 列 {cell_index}")
        if action == "use-left":
            oi = row_map.get(ri)
            if oi is None:
                raise EditError("这一行右侧是新增行，左侧没有可用的对应内容")
            orow = old.rows[oi]
            ocell = _cell_at(orow, cell_index)
            if ocell is None:
                raise EditError("左侧对应位置没有这个元件")
            if bool(ocell.get("biCell")) != bool(cell.get("biCell")):
                raise EditError("左侧元件宽度不同（1 格/2 格），请使用“使用左边栏位（整行）”")
            patches.append({"row": ri, "cell": cell_index, "bytesHex": ocell.get("bytesHex", "")})
            used += 1
            continue
        # Work on the cell bytes for all remaining operations.
        b = bytearray.fromhex(cell.get("bytesHex", ""))
        if len(b) < 4:
            raise EditError("单元格数据为空")
        if action == "place":
            srow = int(edit.get("sourceRow", -1))
            scell_index = int(edit.get("sourceCell", -1))
            if srow < 0 or srow >= len(rows):
                raise EditError("元件模板行号无效")
            scell = _cell_at(rows[srow], scell_index)
            if scell is None:
                raise EditError("找不到要添加的元件模板")
            src = bytearray.fromhex(scell.get("bytesHex", ""))
            if len(src) < 4:
                raise EditError("元件模板数据为空")
            group = str(scell.get("group") or "")
            if group in ("Flow", "Null", "HorizontalLink"):
                raise EditError("这个模板不是可添加的普通元件")
            op1mode = str(scell.get("op1Mode") or "")
            op2mode = str(scell.get("op2Mode") or "")
            if edit.get("typeOpcode") is not None:
                wanted = int(edit["typeOpcode"])
                opts = scell.get("typeOptions") or []
                if isinstance(opts, dict):
                    opts = [opts]
                chosen = next((o for o in opts if int(o.get("opcode", -1)) == wanted), None)
                if chosen is None:
                    raise EditError("不支持的元件类型")
                src[1] = wanted & 0xFF
                op1mode = str(chosen.get("op1Mode") or op1mode)
                op2mode = str(chosen.get("op2Mode") or op2mode)
            op1 = str(edit.get("operand")) if "operand" in edit else default_operand(op1mode, str(scell.get("operand") or ""))
            op21 = str(edit.get("operand2")) if "operand2" in edit else default_operand(op2mode, str(scell.get("operand2") or ""))
            src[2:4] = encode_operand(op1mode, group, op1, str(scell.get("operand") or ""))
            if len(src) >= 6:
                src[4:6] = encode_operand(op2mode, group, op21, str(scell.get("operand2") or ""))
            target_connect = b[0]
            src[0] = target_connect
            target_was_bi = bool(cell.get("biCell"))
            source_is_bi = len(src) >= 8
            if source_is_bi and cell_index > 8:
                raise EditError("2 格元件不能放在最后一列")
            patches.append({"row": ri, "cell": cell_index, "bytesHex": src.hex()})
            if not source_is_bi and target_was_bi:
                line = bytes((0, 13, 0, 0))
                patches.append({"row": ri, "cell": cell_index + 1, "bytesHex": line.hex()})
            used += 1
        elif action == "edit":
            # Optional contact/coil type selection.
            type_opcode = edit.get("typeOpcode")
            if type_opcode is not None:
                op = int(type_opcode)
                opts = cell.get("typeOptions") or []
                if isinstance(opts, dict):
                    opts = [opts]
                chosen = next((o for o in opts if int(o.get("opcode", -1)) == op), None)
                if chosen is None:
                    raise EditError("不支持的元件类型")
                b[1] = op & 0xFF
                cell = dict(cell)
                cell["typeOptions"] = opts
                cell["op1Mode"] = chosen.get("op1Mode", cell.get("op1Mode", ""))
                cell["op2Mode"] = chosen.get("op2Mode", cell.get("op2Mode", ""))
            if "operand" in edit:
                mode = str(cell.get("op1Mode") or "")
                current = str(cell.get("operand") or "")
                opbytes = encode_operand(mode, str(cell.get("group") or ""), str(edit.get("operand", "")), current)
                b[2:4] = opbytes
            if len(b) >= 6 and "operand2" in edit:
                mode2 = str(cell.get("op2Mode") or "")
                current2 = str(cell.get("operand2") or "")
                op2 = encode_operand(mode2, str(cell.get("group") or ""), str(edit.get("operand2", "")), current2)
                b[4:6] = op2
            patches.append({"row": ri, "cell": cell_index, "bytesHex": b.hex()})
            used += 1
        elif action in ("delete", "add-line", "clear-cell"):
            # Deleting a component preserves the rung as a horizontal wire; a
            # separate clear-cell leaves a true empty cell.  The standard
            # MLCEdit loader rejects a broken rung and can show a modal, so the
            # normal delete keeps the wire.
            is_wire = cell.get("group") == "HorizontalLink"
            make_empty = action == "clear-cell" or (action == "delete" and is_wire)
            fill = bytearray(8 if cell.get("biCell") else 4)
            if action == "add-line":
                if cell.get("biCell"):
                    fill[0] = b[0]; fill[1] = 13; fill[4] = 0; fill[5] = 13
                else:
                    fill[0] = b[0]; fill[1] = 13
            elif make_empty:
                if cell.get("biCell"):
                    fill[0] = b[0]; fill[4] = 0
                else:
                    fill[0] = b[0]
            else:
                if cell.get("biCell"):
                    fill[0] = b[0]; fill[1] = 13; fill[4] = 0; fill[5] = 13
                else:
                    fill[0] = b[0]; fill[1] = 13
            patches.append({"row": ri, "cell": cell_index, "bytesHex": fill.hex()})
            used += 1
        elif action == "vertical":
            up = bool(edit.get("up")); down = bool(edit.get("down"))
            clearing = not up and not down
            conn = b[0]
            if clearing:
                conn &= ~12
            else:
                if up:
                    conn |= 4
                if down:
                    conn |= 8
            b[0] = conn
            patches.append({"row": ri, "cell": cell_index, "bytesHex": b.hex()})
            directions = []
            if clearing:
                directions = [("up", -1, 8), ("down", 1, 4)]
            else:
                if up:
                    directions.append(("up", -1, 8))
                if down:
                    directions.append(("down", 1, 4))
            for direction, dr, other_bit in directions:
                nri = ri + dr
                if nri < 0 or nri >= len(rows) or rows[nri].get("isComment"):
                    if clearing:
                        continue
                    raise EditError(("上方" if direction == "up" else "下方") + "没有可连接的元件")
                ncell = _cell_at(rows[nri], cell_index)
                if ncell is None:
                    if clearing:
                        continue
                    raise EditError(("上方" if direction == "up" else "下方") + "同一列没有元件")
                nb = bytearray.fromhex(ncell.get("bytesHex", ""))
                if len(nb) < 4:
                    continue
                if clearing:
                    nb[0] &= ~other_bit
                else:
                    if ncell.get("group") == "Null":
                        raise EditError(("上方" if direction == "up" else "下方") + "是空单元格，请先在该格添加横线或元件")
                    nb[0] |= other_bit
                patches.append({"row": nri, "cell": cell_index, "bytesHex": nb.hex()})
            used += 1
        else:
            raise EditError(f"未知编辑操作: {action}")

    if not patches:
        return {"saved": False, "edited": 0}
    # Preserve the pre-edit file for recovery.  The path is alongside the file
    # because the user may be resolving a Git diff; a backup is harmless to Git.
    import datetime, os
    backup_dir = Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "LadViewer" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = backup_dir / (new_path.stem + "-" + stamp + ".lad")
    if new_path.exists():
        shutil.copy2(new_path, backup)
    apply_raw_patches(new_path, patches, cfg=cfg)
    # Operations that can break ladder connectivity are validated by asking
    # MLCEdit to reopen the result.  If it hangs/fails, restore the pre-edit
    # file so the next diff cannot get stuck on an invalid program.
    risky = any(str(e.get("action")) in ("use-left", "clear-cell", "place") for e in (edits or []))
    if risky:
        try:
            load_raw_model(new_path, cache=False, timeout=25)
        except Exception as exc:
            if backup.exists():
                shutil.copy2(backup, new_path)
            raise EditError("编辑后的梯形图无法通过 MLCEdit 校验，已恢复修改。" + str(exc)) from exc
    return {"saved": True, "edited": used, "backup": str(backup)}
