"""Semantic comparison of two parsed ladder projects."""

from __future__ import annotations

import difflib
import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .model import Comment, Connection, LdObject, Project, Section


@dataclass
class Change:
    section_key: str
    section_title: str
    kind: str  # section | row
    status: str  # add | del | mod
    old_y: Optional[int] = None
    new_y: Optional[int] = None
    details: List[str] = field(default_factory=list)
    block: Optional[int] = None
    old_end_y: Optional[int] = None
    new_end_y: Optional[int] = None
    row_count: int = 1
    old_display_y: Optional[int] = None
    new_display_y: Optional[int] = None


def group_changes(changes: Sequence[Change]) -> List[Change]:
    """Collapse contiguous changed rows into one UI/navigation item.

    The raw diff marks every SequenceMatcher edit block with a block id, so a
    replacement block (modify + extra delete/add) is one item even when its
    statuses differ.  Semantic V12 changes have no block id; they are grouped
    by adjacent rows as a fallback.
    """
    out: List[Change] = []
    current: Optional[Change] = None
    for ch in changes:
        if ch.kind == "section":
            out.append(ch)
            current = None
            continue
        if current is None or not _can_merge(current, ch):
            current = Change(
                section_key=ch.section_key, section_title=ch.section_title,
                kind=ch.kind, status=ch.status, old_y=ch.old_y, new_y=ch.new_y,
                details=list(ch.details), block=ch.block,
                old_end_y=ch.old_end_y if ch.old_end_y is not None else ch.old_y,
                new_end_y=ch.new_end_y if ch.new_end_y is not None else ch.new_y,
                row_count=ch.row_count or 1,
                old_display_y=ch.old_display_y, new_display_y=ch.new_display_y,
            )
            out.append(current)
            continue
        # Merge ch into current.
        statuses = {current.status, ch.status}
        if len(statuses) == 1:
            current.status = next(iter(statuses))
        elif "mod" in statuses or statuses == {"add", "del"}:
            current.status = "mod"
        else:
            current.status = "mod"
        if current.old_y is None:
            current.old_y = ch.old_y
        if current.new_y is None:
            current.new_y = ch.new_y
        if ch.old_y is not None and (current.old_end_y is None or ch.old_y > current.old_end_y):
            current.old_end_y = ch.old_y
        if ch.old_end_y is not None and (current.old_end_y is None or ch.old_end_y > current.old_end_y):
            current.old_end_y = ch.old_end_y
        if ch.new_y is not None and (current.new_end_y is None or ch.new_y > current.new_end_y):
            current.new_end_y = ch.new_y
        if ch.new_end_y is not None and (current.new_end_y is None or ch.new_end_y > current.new_end_y):
            current.new_end_y = ch.new_end_y
        current.row_count += (ch.row_count or 1)
        for d in ch.details:
            if d and d not in current.details:
                current.details.append(d)
    return out


def _can_merge(a: Change, b: Change) -> bool:
    if a.kind != "row" or b.kind != "row" or a.section_key != b.section_key:
        return False
    if a.block is not None and b.block is not None:
        return a.block == b.block
    if a.block is not None or b.block is not None:
        return False
    if b.old_y is not None and a.old_end_y is not None and b.old_y == a.old_end_y + 1:
        return True
    if b.new_y is not None and a.new_end_y is not None and b.new_y == a.new_end_y + 1:
        return True
    return False


@dataclass
class DiffStats:
    added_sections: int = 0
    removed_sections: int = 0
    changed_sections: int = 0
    added_rows: int = 0
    removed_rows: int = 0
    modified_rows: int = 0
    added_objects: int = 0
    removed_objects: int = 0
    modified_objects: int = 0


@dataclass
class DiffResult:
    old: Project
    new: Project
    old_rows: Dict[Tuple[str, int], str] = field(default_factory=dict)
    new_rows: Dict[Tuple[str, int], str] = field(default_factory=dict)
    old_objects: Dict[Tuple[str, int], str] = field(default_factory=dict)
    new_objects: Dict[Tuple[str, int], str] = field(default_factory=dict)
    old_section_status: Dict[str, str] = field(default_factory=dict)
    new_section_status: Dict[str, str] = field(default_factory=dict)
    old_section_changed: Set[str] = field(default_factory=set)
    new_section_changed: Set[str] = field(default_factory=set)
    changes: List[Change] = field(default_factory=list)
    stats: DiffStats = field(default_factory=DiffStats)

    # ---- interfaces used by the renderer ------------------------------
    def row_status(self, side: Optional[str], section_key: str, y: float) -> Optional[str]:
        key = int(round(y))
        if side == "old":
            return self.old_rows.get((section_key, key))
        if side == "new":
            return self.new_rows.get((section_key, key))
        return None

    def object_status(self, side: Optional[str], section_key: str, uid: int) -> Optional[str]:
        if side == "old":
            return self.old_objects.get((section_key, uid))
        if side == "new":
            return self.new_objects.get((section_key, uid))
        return None

    def section_status(self, side: Optional[str], section_key: str) -> Optional[str]:
        if side == "old":
            return self.old_section_status.get(section_key)
        if side == "new":
            return self.new_section_status.get(section_key)
        return None

    def section_has_changes(self, side: Optional[str], section_key: str) -> bool:
        if side == "old":
            return section_key in self.old_section_changed
        if side == "new":
            return section_key in self.new_section_changed
        return False


# ---------------------------------------------------------------------------
# Signatures


def _conn_signature(obj: LdObject, conn: Connection) -> Tuple:
    if conn.source is None:
        return ("?", round(conn.source_xy[0], 3) if conn.source_xy else None,
                round(conn.source_xy[1] - obj.y, 3) if conn.source_xy else None)
    src = conn.source
    # Use the source's *position* as its wiring identity.  Stacking the
    # source's operand/typeName into every downstream target would make a
    # single contact rename light up the whole branch; the source's own row
    # already reports that change.  The vertical offset still catches actual
    # branch rewiring and row-insertion effects.
    return (
        src.kind,
        round(src.x, 3),
        round(src.y - obj.y, 3),
    )


def _intrinsic_signature(obj: LdObject) -> Tuple:
    if obj.kind in ("LeftPowerRail", "RightPowerRail"):
        return (obj.kind, round(obj.x, 3))
    return (
        obj.kind,
        round(obj.x, 3),
        round(obj.width, 3),
        obj.semantic_signature(),
    )


def _connection_signature(obj: LdObject) -> Tuple:
    return tuple(sorted(_conn_signature(obj, c) for c in obj.connections))


def _object_signature(obj: LdObject) -> Tuple:
    return (_intrinsic_signature(obj), _connection_signature(obj))


def _row_objects(sec: Section, y: int) -> List[LdObject]:
    return sorted(
        [o for o in sec.objects if o.kind not in ("LeftPowerRail", "RightPowerRail") and int(round(o.y)) == y],
        key=lambda o: (o.x, o.kind, o.uid),
    )


def _row_comments(sec: Section, y: int) -> List[Comment]:
    return sorted([c for c in sec.comments if int(round(c.y)) == y], key=lambda c: (c.x, c.uid))


def _row_base_signature(sec: Section, y: int) -> Tuple:
    """Row signature used for alignment; ignores connection geometry."""
    objs = tuple(_intrinsic_signature(o) for o in _row_objects(sec, y))
    comments = tuple((round(c.x, 3), c.text) for c in _row_comments(sec, y))
    return objs, comments


def _row_signature(sec: Section, y: int) -> Tuple:
    objs = tuple(_object_signature(o) for o in _row_objects(sec, y))
    comments = tuple((round(c.x, 3), c.text) for c in _row_comments(sec, y))
    return objs, comments


def _all_y_values(sec: Section) -> List[int]:
    lo = int(math.floor(min(sec.min_y, sec.max_y)))
    hi = int(math.ceil(max(sec.min_y, sec.max_y)))
    return list(range(lo, hi + 1))


# ---------------------------------------------------------------------------
# Object-level change descriptions


def _describe_object_change(old: LdObject, new: LdObject) -> List[str]:
    details: List[str] = []
    old_label = old.label()
    new_label = new.label()

    if old.kind in ("Contact", "Coil") and new.kind in ("Contact", "Coil"):
        if old.operand != new.operand:
            details.append(f"{old.operand or '?'} → {new.operand or '?'}")
        if old.negated != new.negated:
            details.append(f"{new.operand or '?'}: negated changed")
        if old.edge != new.edge:
            old_e = f" ({old.edge})" if old.edge else ""
            new_e = f" ({new.edge})" if new.edge else ""
            details.append(f"{new.operand or '?'}: edge{old_e or ' -'} →{new_e or ' -'}")
    elif old.kind == "LDBlock" and new.kind == "LDBlock":
        if old.type_name != new.type_name:
            details.append(f"{old.type_name or '?'} → {new.type_name or '?'}")
        if tuple(sorted(v.signature() for v in old.variables)) != tuple(sorted(v.signature() for v in new.variables)):
            details.append(f"{new.type_name or 'LDBlock'} operands changed")
    elif old_label != new_label:
        details.append(f"{old_label or '?'} → {new_label or '?'}")

    # Wiring differences are useful even when the component text is identical.
    conn_changed = _connection_signature(old) != _connection_signature(new)
    if conn_changed and not details:
        details.append(f"{new_label or new.kind} wiring changed")
    elif conn_changed:
        # The component itself also changed, so avoid a second long sentence.
        details.append("wiring changed")

    return details


def _labels_for_objects(objs: Iterable[LdObject]) -> List[str]:
    out: List[str] = []
    for o in objs:
        lab = o.label()
        if o.kind == "LDBlock":
            out.append(f"{lab}")
        else:
            out.append(f"{lab} {o.operand}" if lab and o.operand and lab != o.operand else (lab or o.kind))
    return out


def _match_objects(old_objs: Sequence[LdObject], new_objs: Sequence[LdObject]):
    """Match by horizontal position and kind; returns (old,new) pairs and leftovers."""
    old_by_key: Dict[Tuple, List[LdObject]] = {}
    new_by_key: Dict[Tuple, List[LdObject]] = {}
    for o in old_objs:
        old_by_key.setdefault((o.kind, round(o.x, 3)), []).append(o)
    for o in new_objs:
        new_by_key.setdefault((o.kind, round(o.x, 3)), []).append(o)
    pairs = []
    for key in sorted(set(old_by_key) & set(new_by_key)):
        a = old_by_key[key]
        b = new_by_key[key]
        for i in range(min(len(a), len(b))):
            pairs.append((a[i], b[i]))
    old_left = []
    new_left = []
    matched_old = {id(a) for a, _ in pairs}
    matched_new = {id(b) for _, b in pairs}
    for o in old_objs:
        if id(o) not in matched_old:
            old_left.append(o)
    for o in new_objs:
        if id(o) not in matched_new:
            new_left.append(o)
    return pairs, old_left, new_left


# ---------------------------------------------------------------------------
# Main diff


def _mark_rows(diff: DiffResult, side: str, sec_key: str, y: int, status: str) -> None:
    if side == "old":
        diff.old_rows[(sec_key, y)] = status
    else:
        diff.new_rows[(sec_key, y)] = status


def _mark_objects(diff: DiffResult, side: str, sec_key: str, objs: Iterable[LdObject], status: str) -> None:
    target = diff.old_objects if side == "old" else diff.new_objects
    for o in objs:
        if o.kind in ("LeftPowerRail", "RightPowerRail"):
            continue
        target[(sec_key, o.uid)] = status


def _inc(diff: DiffResult, field_name: str, n: int = 1) -> None:
    setattr(diff.stats, field_name, getattr(diff.stats, field_name) + n)


def _section_rows(sec: Section) -> List[int]:
    return _all_y_values(sec)


def _process_row_pair(diff: DiffResult, old_sec: Section, new_sec: Section, old_y: int, new_y: int) -> None:
    old_objs = _row_objects(old_sec, old_y)
    new_objs = _row_objects(new_sec, new_y)
    old_comments = _row_comments(old_sec, old_y)
    new_comments = _row_comments(new_sec, new_y)
    pairs, old_left, new_left = _match_objects(old_objs, new_objs)
    details: List[str] = []
    for a, b in pairs:
        ds = _describe_object_change(a, b)
        if ds:
            diff.old_objects[(old_sec.key, a.uid)] = "mod"
            diff.new_objects[(new_sec.key, b.uid)] = "mod"
            _inc(diff, "modified_objects")
            details.extend(ds)
    if old_left:
        _mark_objects(diff, "old", old_sec.key, old_left, "del")
        _inc(diff, "removed_objects", len(old_left))
        details.extend(f"− {x}" for x in _labels_for_objects(old_left))
    if new_left:
        _mark_objects(diff, "new", new_sec.key, new_left, "add")
        _inc(diff, "added_objects", len(new_left))
        details.extend(f"+ {x}" for x in _labels_for_objects(new_left))
    if [c.text for c in old_comments] != [c.text for c in new_comments]:
        details.append("comment changed")
    if not details:
        details.append("wiring changed")
    _mark_rows(diff, "old", old_sec.key, old_y, "mod")
    _mark_rows(diff, "new", new_sec.key, new_y, "mod")
    _inc(diff, "modified_rows")
    diff.changes.append(
        Change(
            section_key=new_sec.key,
            section_title=new_sec.title,
            kind="row",
            status="mod",
            old_y=old_y,
            new_y=new_y,
            details=_dedupe(details),
        )
    )


def _diff_section_pair(diff: DiffResult, old_sec: Section, new_sec: Section) -> None:
    old_ys = _section_rows(old_sec)
    new_ys = _section_rows(new_sec)
    old_base = [_row_base_signature(old_sec, y) for y in old_ys]
    new_base = [_row_base_signature(new_sec, y) for y in new_ys]

    # Align on the semantic content first (type, position, operand, comment).
    # Wiring is checked after alignment, so inserting a row does not make every
    # connection that crosses it look like an unrelated logic edit.
    matcher = difflib.SequenceMatcher(a=old_base, b=new_base, autojunk=False)
    section_changed = False

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                old_y = old_ys[i1 + k]
                new_y = new_ys[j1 + k]
                if _row_signature(old_sec, old_y) != _row_signature(new_sec, new_y):
                    _process_row_pair(diff, old_sec, new_sec, old_y, new_y)
                    section_changed = True
            continue

        section_changed = True
        if tag == "replace":
            n = min(i2 - i1, j2 - j1)
            for k in range(n):
                _process_row_pair(diff, old_sec, new_sec, old_ys[i1 + k], new_ys[j1 + k])
            for k in range(n, i2 - i1):
                old_y = old_ys[i1 + k]
                _mark_rows(diff, "old", old_sec.key, old_y, "del")
                _inc(diff, "removed_rows")
                objs = _row_objects(old_sec, old_y)
                _mark_objects(diff, "old", old_sec.key, objs, "del")
                _inc(diff, "removed_objects", len(objs))
                diff.changes.append(Change(
                    section_key=old_sec.key, section_title=old_sec.title, kind="row", status="del",
                    old_y=old_y, details=[f"− {x}" for x in _labels_for_objects(objs)] or ["row removed"]
                ))
            for k in range(n, j2 - j1):
                new_y = new_ys[j1 + k]
                _mark_rows(diff, "new", new_sec.key, new_y, "add")
                _inc(diff, "added_rows")
                objs = _row_objects(new_sec, new_y)
                _mark_objects(diff, "new", new_sec.key, objs, "add")
                _inc(diff, "added_objects", len(objs))
                diff.changes.append(Change(
                    section_key=new_sec.key, section_title=new_sec.title, kind="row", status="add",
                    new_y=new_y, details=[f"+ {x}" for x in _labels_for_objects(objs)] or ["row added"]
                ))
        elif tag == "delete":
            for old_y in old_ys[i1:i2]:
                _mark_rows(diff, "old", old_sec.key, old_y, "del")
                _inc(diff, "removed_rows")
                objs = _row_objects(old_sec, old_y)
                _mark_objects(diff, "old", old_sec.key, objs, "del")
                _inc(diff, "removed_objects", len(objs))
                diff.changes.append(Change(
                    section_key=old_sec.key, section_title=old_sec.title, kind="row", status="del",
                    old_y=old_y, details=[f"− {x}" for x in _labels_for_objects(objs)] or ["row removed"]
                ))
        elif tag == "insert":
            for new_y in new_ys[j1:j2]:
                _mark_rows(diff, "new", new_sec.key, new_y, "add")
                _inc(diff, "added_rows")
                objs = _row_objects(new_sec, new_y)
                _mark_objects(diff, "new", new_sec.key, objs, "add")
                _inc(diff, "added_objects", len(objs))
                diff.changes.append(Change(
                    section_key=new_sec.key, section_title=new_sec.title, kind="row", status="add",
                    new_y=new_y, details=[f"+ {x}" for x in _labels_for_objects(objs)] or ["row added"]
                ))

    if section_changed:
        diff.old_section_changed.add(old_sec.key)
        diff.new_section_changed.add(new_sec.key)
        _inc(diff, "changed_sections")


def _dedupe(items: Sequence[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for x in items:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def diff_projects(old: Project, new: Project) -> DiffResult:
    diff = DiffResult(old=old, new=new)

    old_by_key = {s.key: s for s in old.sections}
    new_by_key = {s.key: s for s in new.sections}
    ordered_keys = [s.key for s in new.sections]
    ordered_keys.extend([s.key for s in old.sections if s.key not in new_by_key])

    for key in ordered_keys:
        old_sec = old_by_key.get(key)
        new_sec = new_by_key.get(key)
        if old_sec is not None and new_sec is not None:
            _diff_section_pair(diff, old_sec, new_sec)
            continue
        if old_sec is not None:
            diff.old_section_status[key] = "del"
            diff.old_section_changed.add(key)
            _inc(diff, "removed_sections")
            diff.changes.append(Change(
                section_key=key, section_title=old_sec.title, kind="section", status="del",
                details=["section removed"]
            ))
        if new_sec is not None:
            diff.new_section_status[key] = "add"
            diff.new_section_changed.add(key)
            _inc(diff, "added_sections")
            diff.changes.append(Change(
                section_key=key, section_title=new_sec.title, kind="section", status="add",
                details=["section added"]
            ))

    # Stable order for the UI: new project's section order, then removed
    # sections; within a section, ascending row number.
    order = {key: i for i, key in enumerate([s.key for s in new.sections])}
    for i, s in enumerate(old.sections):
        order.setdefault(s.key, len(order) + i)

    def change_sort_key(c: Change):
        y = c.new_y if c.new_y is not None else (c.old_y if c.old_y is not None else -1)
        return (order.get(c.section_key, 1_000_000), y, 0 if c.kind == "section" else 1)

    diff.changes.sort(key=change_sort_key)
    return diff
