"""Read a Syntec V12 IEC 61131-10 PLC.xml into a small ladder model."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .resources import CommentResources, load_resources

XSI = "{http://www.w3.org/2001/XMLSchema-instance}"


def _ln(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


@dataclass
class Var:
    scope: str
    parameter: str
    identifier: str

    def compact(self) -> str:
        if self.parameter and self.identifier:
            return f"{self.parameter}={self.identifier}"
        return self.identifier or self.parameter

    def signature(self) -> Tuple[str, str, str]:
        return (self.scope, self.parameter, self.identifier)


@dataclass
class OutputPoint:
    id: str
    x: float
    y: float


@dataclass
class InputPoint:
    x: float
    y: float
    relx: float
    rely: float


@dataclass
class Connection:
    source_id: str
    source: Optional["LdObject"] = None
    path: List[Tuple[float, float]] = field(default_factory=list)
    # Path is stored from target input -> intermediate points -> source output
    # in absolute ladder coordinates. The final source is filled in after all
    # output points have been indexed.
    source_xy: Optional[Tuple[float, float]] = None
    target_xy: Optional[Tuple[float, float]] = None

    def normalize(self) -> None:
        """Remove duplicate points and make every segment orthogonal."""
        if not self.path:
            return
        pts: List[Tuple[float, float]] = []
        for p in self.path:
            f = (round(p[0], 4), round(p[1], 4))
            if not pts or pts[-1] != f:
                pts.append(f)
        out: List[Tuple[float, float]] = [pts[0]]
        for b in pts[1:]:
            a = out[-1]
            if a[0] != b[0] and a[1] != b[1]:
                # Turn at the x of the current segment's start first. This
                # matches the way the editor represents a branch point.
                out.append((b[0], a[1]))
            if out[-1] != b:
                out.append(b)
        self.path = out


@dataclass
class LdObject:
    uid: int
    global_id: str
    kind: str  # Contact / Coil / LDBlock / LeftPowerRail / RightPowerRail
    x: float
    y: float
    width: float = 1.0
    height: float = 1.0
    operand: str = ""
    type_name: str = ""
    negated: bool = False
    edge: str = ""
    attrs: Dict[str, str] = field(default_factory=dict)
    variables: List[Var] = field(default_factory=list)
    input_points: List[InputPoint] = field(default_factory=list)
    output_points: List[OutputPoint] = field(default_factory=list)
    connections: List[Connection] = field(default_factory=list)
    device_comment: str = ""

    def label(self) -> str:
        if self.kind in ("Contact", "Coil"):
            return self.operand or "?"
        if self.kind == "LDBlock":
            return self.type_name or "?"
        return ""

    def semantic_signature(self) -> Tuple:
        """Identity used to match objects between two versions."""
        if self.kind in ("Contact", "Coil"):
            base = (self.kind, self.operand, self.negated, self.edge)
        elif self.kind == "LDBlock":
            base = (
                self.kind,
                self.type_name,
                tuple(sorted(v.signature() for v in self.variables)),
            )
        elif self.kind in ("LeftPowerRail", "RightPowerRail"):
            base = (self.kind,)
        else:
            base = (self.kind, self.operand, self.type_name, self.negated, self.edge)
        return base

    def tooltip(self) -> str:
        lines = [f"{self.kind} globalId={self.global_id} @({self.x:g}, {self.y:g})"]
        if self.operand:
            lines.append(f"operand: {self.operand}")
        if self.device_comment:
            lines.append(f"comment: {self.device_comment}")
        if self.type_name:
            lines.append(f"type: {self.type_name}")
        if self.negated:
            lines.append("negated")
        if self.edge:
            lines.append(f"edge: {self.edge}")
        for v in self.variables:
            if v.parameter or v.identifier:
                lines.append(f"{v.scope}: {v.parameter or '-'} = {v.identifier or '-'}")
        return "\n".join(lines)

    def block_summary(self) -> str:
        parts: List[str] = []
        for scope, title in (("IN", "IN"), ("OUT", "OUT"), ("INOUT", "IO")):
            vals = [v for v in self.variables if v.scope == scope]
            if not vals:
                continue
            bits = []
            for v in vals:
                if not v.identifier:
                    continue
                if v.parameter and v.parameter not in ("IN", "OUT"):
                    bits.append(f"{v.parameter}={v.identifier}")
                else:
                    bits.append(v.identifier)
            if bits:
                parts.append(f"{title} " + " ".join(bits))
        return "  ".join(parts)

    def input_source_signature(self, source_sig) -> Tuple:
        return tuple(sorted(source_sig))


@dataclass
class Comment:
    uid: int
    x: float
    y: float
    text_id: str
    text: str = ""


@dataclass
class Section:
    key: str
    program: str
    body: str
    rung_index: int
    title: str
    objects: List[LdObject] = field(default_factory=list)
    comments: List[Comment] = field(default_factory=list)
    left_rail_x: float = 0.0
    right_rail_x: float = 12.0
    min_y: float = 0.0
    max_y: float = 0.0

    @property
    def rows(self) -> int:
        return max(1, int(math.floor(self.max_y - self.min_y)) + 1)

    def objects_at(self, y: float) -> List[LdObject]:
        return [o for o in self.objects if int(round(o.y)) == int(round(y))]

    def comments_at(self, y: float) -> List[Comment]:
        return [c for c in self.comments if int(round(c.y)) == int(round(y))]


@dataclass
class Project:
    xml_path: Path
    resources: CommentResources
    sections: List[Section]
    title: str = "PLC"

    def total_objects(self) -> int:
        return sum(len(s.objects) for s in self.sections)


def _point(el, name="RelPosition") -> Optional[Tuple[float, float]]:
    # RelPosition lives in the usual IEC XML namespace, while a few
    # callers/tools may emit an unqualified tag. Match by local name so
    # both forms work.
    for child in el:
        if _ln(child.tag) != name:
            continue
        return (float(child.attrib.get("x", "0")), float(child.attrib.get("y", "0")))
    return None


def _vars(obj: ET.Element, ns: str) -> List[Var]:
    out: List[Var] = []
    for tag, scope in (("InputVariables", "IN"), ("OutputVariables", "OUT"), ("InOutVariables", "INOUT")):
        sec = obj.find(ns + tag)
        if sec is None:
            continue
        for v in sec:
            if _ln(v.tag) not in ("InputVariable", "OutputVariable", "InOutVariable"):
                continue
            out.append(
                Var(
                    scope=scope,
                    parameter=(v.attrib.get("parameterName") or "").strip(),
                    identifier=(v.attrib.get("identifier") or "").strip(),
                )
            )
    return out


def parse_project(xml_path: str | Path, language: Optional[str] = None) -> Project:
    xml_path = Path(xml_path)
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = (root.tag.split("}", 1)[0] + "}") if root.tag.startswith("{") else ""

    resources = load_resources(xml_path, language)

    sections: List[Section] = []
    section_counter = 0

    programs = [e for e in root.iter(ns + "Program")] if ns else [e for e in root.iter("Program")]
    for program in programs:
        program_name = program.attrib.get("name") or "Program"
        bodies = []
        for child in list(program):
            if _ln(child.tag) in ("MainBody", "SubBody"):
                bodies.append(child)
        if not bodies:
            body = program.find(ns + "MainBody")
            if body is not None:
                bodies = [body]
        for body in bodies:
            body_name = body.attrib.get("name") or "Body"
            rungs = [e for e in body.iter(ns + "Rung")] if ns else [e for e in body.iter("Rung")]
            for rung_index, rung in enumerate(rungs):
                section_counter += 1
                title = f"{program_name} / {body_name}"
                if len(rungs) > 1:
                    title += f" / #{rung_index + 1}"
                sec = Section(
                    key=f"{program_name}/{body_name}/{rung_index}",
                    program=program_name,
                    body=body_name,
                    rung_index=rung_index,
                    title=title,
                )
                _parse_rung(rung, ns, sec, resources)
                sections.append(sec)

    def _program_order(section: Section) -> int:
        name = (section.program or "").lower()
        if name.startswith("fast"):
            return 0
        if name.startswith("normal"):
            return 1
        return 2

    # MLCEdit/PLC raw programs show the fast-scan area first, ending at FEND,
    # then the normal program.  The V12 XML lists Normal before Fast, so sort
    # explicitly instead of inheriting that order.
    sections.sort(key=lambda s: (_program_order(s), s.rung_index))

    # MLCEdit ends the fast-scan area at a FEND row before the normal program.
    # The V12 project has no FEND object, so add a read-only divider section at
    # the same position.  This also makes the 30-row fast/FEND offset explicit.
    has_fast = any((s.program or "").lower().startswith("fast") for s in sections)
    has_normal = any((s.program or "").lower().startswith("normal") for s in sections)
    if has_fast and has_normal:
        insert_at = 0
        for idx, sec in enumerate(sections):
            if (sec.program or "").lower().startswith("fast"):
                insert_at = idx + 1
        sections.insert(
            insert_at,
            Section(
                key="Fast/FEND",
                program="FEND",
                body="",
                rung_index=0,
                title="FEND / 快速扫描结束",
            ),
        )

    return Project(
        xml_path=xml_path,
        resources=resources,
        sections=sections,
        title=xml_path.stem,
    )


def _parse_rung(rung: ET.Element, ns: str, sec: Section, resources: CommentResources) -> None:
    object_els = [e for e in list(rung) if _ln(e.tag) == "LdObject"]
    common_els = [e for e in list(rung) if _ln(e.tag) == "CommonObject"]

    objects: List[LdObject] = []
    for idx, el in enumerate(object_els):
        pos = _point(el)
        if pos is None:
            continue
        kind = el.attrib.get(XSI + "type") or ""
        obj = LdObject(
            uid=idx,
            global_id=el.attrib.get("globalId") or "",
            kind=kind,
            x=pos[0],
            y=pos[1],
            operand=el.attrib.get("operand") or "",
            type_name=el.attrib.get("typeName") or "",
            negated=(el.attrib.get("negated", "").lower() == "true"),
            edge=el.attrib.get("edge") or "",
            attrs=dict(el.attrib),
            variables=_vars(el, ns),
        )
        obj.device_comment = resources.device_comment(obj.operand) if obj.operand else ""
        objects.append(obj)

    # Index every output point (connection ids are scoped to a rung).
    outputs: Dict[str, Tuple[LdObject, float, float]] = {}
    for obj, el in zip(objects, [e for e in object_els if _point(e) is not None]):
        for out in el.findall(ns + "ConnectionPointOut"):
            rel = _point(out)
            if rel is None:
                continue
            cid = out.attrib.get("connectionPointOutId") or ""
            ax, ay = obj.x + rel[0], obj.y + rel[1]
            obj.output_points.append(OutputPoint(cid, ax, ay))
            outputs[cid] = (obj, ax, ay)

    # Parse input points and connections now that source output coordinates are known.
    for obj, el in zip(objects, [e for e in object_els if _point(e) is not None]):
        for inp in el.findall(ns + "ConnectionPointIn"):
            rel = _point(inp)
            if rel is None:
                continue
            tx, ty = obj.x + rel[0], obj.y + rel[1]
            obj.input_points.append(InputPoint(tx, ty, rel[0], rel[1]))
            for conn_el in inp.findall(ns + "Connection"):
                sid = conn_el.attrib.get("refConnectionPointOutId") or ""
                c = Connection(source_id=sid, target_xy=(tx, ty), source_xy=(tx, ty))
                path: List[Tuple[float, float]] = [(tx, ty)]
                for rp in conn_el.findall(ns + "RelPosition"):
                    path.append((tx + float(rp.attrib.get("x", "0")), ty + float(rp.attrib.get("y", "0"))))
                info = outputs.get(sid)
                if info is not None:
                    src_obj, sx, sy = info
                    c.source = src_obj
                    c.source_xy = (sx, sy)
                    path.append((sx, sy))
                else:
                    # Keep the unresolved endpoint so the wire is still visible.
                    path.append((tx, ty))
                c.path = path
                c.normalize()
                obj.connections.append(c)

    # Widths from the rightmost connection point. Rails have zero width.
    for obj in objects:
        if obj.kind in ("LeftPowerRail", "RightPowerRail"):
            obj.width = 0.0
        else:
            if obj.output_points:
                obj.width = max(0.0, max(p.x for p in obj.output_points) - obj.x)
            elif obj.kind in ("Contact", "Coil"):
                obj.width = 1.0
            else:
                obj.width = max(1.0, obj.width if obj.width else 1.0)

    # Parse comments.
    comments: List[Comment] = []
    for cidx, el in enumerate(common_els):
        ctype = el.attrib.get(XSI + "type") or ""
        if ctype and ctype != "Comment":
            continue
        pos = _point(el)
        if pos is None:
            continue
        content = el.find(ns + "Content")
        text_id = (content.text or "").strip() if content is not None else ""
        comments.append(
            Comment(
                uid=cidx,
                x=pos[0],
                y=pos[1],
                text_id=text_id,
                text=resources.resolve(text_id),
            )
        )

    rails = [o for o in objects if o.kind in ("LeftPowerRail", "RightPowerRail")]
    if rails:
        left = [o for o in rails if o.kind == "LeftPowerRail"]
        right = [o for o in rails if o.kind == "RightPowerRail"]
        sec.left_rail_x = min((o.x for o in left), default=min(o.x for o in rails))
        sec.right_rail_x = max((o.x for o in right), default=max(o.x for o in rails))
    else:
        xs = [o.x + o.width for o in objects] or [12.0]
        sec.left_rail_x = 0.0
        sec.right_rail_x = max(xs + [12.0])

    ys: List[float] = [o.y for o in objects] + [c.y for c in comments]
    # A rail starts at y=0, so include it as an extent clue.
    if rails:
        ys.extend(o.y for o in rails)
    sec.min_y = min(ys) if ys else 0.0
    sec.max_y = max(ys) if ys else 0.0
    sec.objects = objects
    sec.comments = comments
