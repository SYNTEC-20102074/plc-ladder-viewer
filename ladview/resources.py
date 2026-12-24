"""Loading Syntec comment resources that sit next to a PLC.xml project."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Optional


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _load_map(path: Path) -> Dict[str, str]:
    if not path.is_file():
        return {}
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return {}
    out: Dict[str, str] = {}
    for el in root.iter():
        if _local_name(el.tag) not in ("Message", "message", "String", "Entry"):
            continue
        ident = el.attrib.get("ID") or el.attrib.get("Id") or el.attrib.get("id")
        content = el.attrib.get("Content")
        if content is None:
            content = el.attrib.get("content")
        if content is None:
            content = (el.text or "").strip()
        if ident is not None:
            out[ident] = content
    return out


def _project_root(xml_path: Path) -> Optional[Path]:
    """Find the OpenPLC project root that owns a Maker/PLC/PLC.xml."""
    p = xml_path.resolve()
    candidates = [p.parent, *p.parents]
    for cand in candidates:
        if (cand / "Maker" / "PLC").is_dir() or (cand / "Maker" / "Res").is_dir():
            return cand
    # Also accept being handed the Maker/PLC directory or the Maker directory.
    if p.is_dir():
        if p.name.lower() == "plc" and p.parent.name == "Maker":
            return p.parent.parent
        if p.parent.name == "Maker":
            return p.parent.parent
    return None


def available_languages(xml_path: Path) -> list[str]:
    root = _project_root(xml_path)
    if root is None:
        return []
    res = root / "Maker" / "Res"
    if not res.is_dir():
        return []
    return sorted(d.name for d in res.iterdir() if d.is_dir())


@dataclass
class CommentResources:
    language: str = ""
    project_root: Optional[Path] = None
    maps: Dict[str, str] = field(default_factory=dict)
    device_maps: Dict[str, str] = field(default_factory=dict)
    line_count: int = 0

    def resolve(self, text: Optional[str]) -> str:
        if not text:
            return ""
        text = str(text).strip()
        if not text:
            return ""
        if text in self.maps:
            return self.maps[text]
        # Occasionally a resource is embedded as a plain string rather than an ID.
        return text

    def device_comment(self, operand: str) -> str:
        m = re.match(r"^([A-Za-z]+)(.*)$", operand or "")
        if not m:
            return ""
        suffix = m.group(2)
        # DevCmt::I::ID=10 / DevCmt::R::ID=4.8 / DevCmt::A::ID=1
        for dev in (m.group(1)[0].upper(), m.group(1).upper()):
            key = f"{dev}::ID={suffix}"
            if key in self.device_maps:
                return self.device_maps[key]
        return ""


def load_resources(xml_path: Path, language: Optional[str] = None) -> CommentResources:
    xml_path = Path(xml_path)
    root = _project_root(xml_path)
    if root is None:
        return CommentResources(project_root=None)

    langs = available_languages(xml_path)
    if language and language.upper() in ("CHT", "CHS"):
        lang = language.upper()
    elif "CHT" in langs:
        lang = "CHT"
    elif "CHS" in langs:
        lang = "CHS"
    elif langs:
        lang = langs[0]
    else:
        lang = "CHT"

    maps: Dict[str, str] = {}
    device_maps: Dict[str, str] = {}

    # LineCmt / VarCmt / BodyTitle are in Maker/Res. DeviceCmt lives in the
    # shared OCRes tree in a standard DiskC layout.
    candidates = [
        root / "Maker" / "Res" / lang / "String",
        root / "OpenCnc Shared" / "OCRes" / lang / "String",
        root / "OCRes" / lang / "String",
    ]
    for directory in candidates:
        if not directory.is_dir():
            continue
        for filename in ("LineCmt.xml", "VarCmt.xml", "BodyTitle.xml", "DeviceCmt.xml"):
            data = _load_map(directory / filename)
            if filename == "DeviceCmt.xml":
                for key, value in data.items():
                    # Convert DevCmt::I::ID=10 -> I::ID=10.
                    short = key
                    if short.startswith("DevCmt::"):
                        short = short[len("DevCmt::"):]
                    device_maps[short] = value
            else:
                maps.update(data)

    return CommentResources(
        language=lang,
        project_root=root,
        maps=maps,
        device_maps=device_maps,
        line_count=sum(1 for k in maps if k.startswith("LineCmt::")),
    )
