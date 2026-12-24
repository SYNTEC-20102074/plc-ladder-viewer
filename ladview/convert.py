"""Bridge from a V10 ladder .lad file to the V12 XML the renderer consumes."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Dict, Optional, Tuple

TOOL_ROOT = Path(__file__).resolve().parent.parent
CACHE_SCHEMA = "converted-v1"


class ConversionError(RuntimeError):
    pass


def load_config() -> dict:
    cfg = TOOL_ROOT / "ladview.config.json"
    if cfg.is_file():
        try:
            return json.loads(cfg.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def find_plctool_root(explicit: Optional[str] = None) -> Optional[Path]:
    if explicit:
        p = Path(explicit)
        if p.is_dir():
            return p.resolve()
        raise ConversionError("plctool root does not exist: " + explicit)

    env = os.environ.get("PLCTOOL_ROOT")
    if env:
        p = Path(env)
        if p.is_dir():
            return p.resolve()
        raise ConversionError("PLCTOOL_ROOT does not exist: " + env)

    config = load_config()
    cfg = config.get("plctool_root")
    if cfg:
        p = Path(cfg)
        if p.is_dir():
            return p.resolve()

    candidates = []
    # plctool.bat / plctool.cmd on PATH.
    for name in ("plctool", "plctool.bat", "plctool.cmd"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found).resolve().parent)
    candidates.extend([
        Path.home() / ".usertools" / "plctool",
        Path.cwd() / "plctool-2.0.0",
        TOOL_ROOT / "plctool-2.0.0",
    ])

    # A nearby unpacked plctool-2.0.0 next to the source tree.
    for parent in [TOOL_ROOT, *TOOL_ROOT.parents, Path.cwd(), *Path.cwd().parents]:
        candidates.append(parent / "plctool-2.0.0")

    seen = set()
    for p in candidates:
        try:
            key = str(p.resolve())
        except Exception:
            key = str(p)
        if key in seen:
            continue
        seen.add(key)
        if (p / "bin" / "PLC_Switch.dll").is_file():
            return p.resolve()
    return None


def find_lad_to_xml() -> Path:
    env = os.environ.get("LADVIEW_LADTOXML")
    if env:
        p = Path(env)
        if p.is_file():
            return p.resolve()
        raise ConversionError("LADVIEW_LADTOXML does not exist: " + env)

    candidates = [
        TOOL_ROOT / "bin" / "LadToXml" / "LadToXml.dll",
        TOOL_ROOT / "src" / "LadToXml" / "bin" / "Release" / "net6.0" / "LadToXml.dll",
        TOOL_ROOT / "src" / "LadToXml" / "bin" / "Debug" / "net6.0" / "LadToXml.dll",
    ]
    for p in candidates:
        if p.is_file():
            return p.resolve()
    raise ConversionError(
        "LadToXml helper not found. Build it with:\n"
        "  dotnet publish src\\LadToXml\\LadToXml.csproj -c Release -o bin\\LadToXml\n"
        "Expected one of: " + ", ".join(str(x) for x in candidates)
    )


def convert_lad(lad_path: str | Path, lang: str, plctool_root: Optional[str | Path] = None,
                out_root: Optional[str | Path] = None) -> Tuple[Path, dict, Path]:
    """Convert one .lad file into a V12 project tree.

    Returns (xml_path, helper_result, temp_root).  The caller may delete
    temp_root when it is done with the XML and comment resources.  Supplying
    out_root keeps the converted tree at that location and then temp_root is
    the same directory.
    """
    lad_path = Path(lad_path).resolve()
    if not lad_path.is_file():
        raise ConversionError("LAD file not found: " + str(lad_path))

    root = find_plctool_root(str(plctool_root) if plctool_root else None)
    if root is None:
        raise ConversionError(
            "plctool root not found. Pass --plctool-root, set PLCTOOL_ROOT, "
            "or put it in ladview.config.json (key: plctool_root)."
        )
    helper = find_lad_to_xml()
    dotnet = shutil.which("dotnet")
    if not dotnet:
        raise ConversionError("dotnet was not found on PATH (the LadToXml helper needs .NET 6 runtime).")

    temp = Path(tempfile.mkdtemp(prefix="ladview_"))
    if out_root is not None:
        out = Path(out_root).resolve()
    else:
        out = temp
    result_path = temp / "convert.json"
    try:
        cmd = [
            dotnet, str(helper), str(root), str(lad_path), str(out), lang, str(result_path)
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if not result_path.is_file():
            raise ConversionError(
                "LadToXml did not write a result file (exit %s).\nstdout:\n%s\nstderr:\n%s"
                % (proc.returncode, proc.stdout.strip(), proc.stderr.strip())
            )
        result = json.loads(result_path.read_text(encoding="utf-8-sig"))
        if not result.get("success"):
            err = result.get("error") or ""
            details = result.get("errors") or []
            msg = "LadToXml conversion failed"
            if proc.returncode:
                msg += " (exit %s)" % proc.returncode
            if err:
                msg += ":\n" + str(err)
            if details:
                msg += "\nconversion details:\n" + json.dumps(details, ensure_ascii=False, indent=2)
            if proc.stderr.strip():
                msg += "\nstderr:\n" + proc.stderr.strip()
            raise ConversionError(msg)
        xml = result.get("xml")
        if not xml or not Path(xml).is_file():
            raise ConversionError("LadToXml reported success but no PLC.xml was produced.")
        # The helper's result JSON lives in a private temp dir.  Remove that
        # dir after a successful explicit out_root conversion.  When out_root
        # is None, the XML tree itself is in temp, so the caller owns cleanup.
        if out_root is not None:
            shutil.rmtree(temp, ignore_errors=True)
        return Path(xml), result, (out if out_root is not None else temp)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_base() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path(tempfile.gettempdir())
    return base / "LadViewer" / "cache" / "converted"


def _fingerprint(path: Path) -> str:
    try:
        st = path.stat()
        return f"{path}|{st.st_size}|{st.st_mtime_ns}"
    except OSError:
        return f"{path}|missing"


def convert_lad_cached(lad_path: str | Path, lang: str, plctool_root: Optional[str | Path] = None
                       ) -> Tuple[Path, dict, Optional[Path]]:
    """Convert a .lad file, reusing a content-addressed V12 output when possible.

    The cache key covers the .lad bytes, language, plctool root and the helper /
    PLC_Switch / resource file identities.  Different file names with the same
    bytes share the converted XML.  Returns (xml_path, result, temp_to_cleanup).
    """
    lad_path = Path(lad_path).resolve()
    if not lad_path.is_file():
        raise ConversionError("LAD file not found: " + str(lad_path))

    root = find_plctool_root(str(plctool_root) if plctool_root else None)
    if root is None:
        raise ConversionError(
            "plctool root not found. Pass --plctool-root, set PLCTOOL_ROOT, "
            "or put it in ladview.config.json (key: plctool_root)."
        )
    helper = find_lad_to_xml()
    lang = lang or "CHT"

    key_parts = [
        CACHE_SCHEMA,
        _sha256_file(lad_path),
        lang,
        str(root),
        _fingerprint(helper),
        _fingerprint(root / "bin" / "PLC_Switch.dll"),
        _fingerprint(root / "bin" / "PLCDataViewSDK.dll"),
        _fingerprint(root / "res" / "SyntecStdPOUDef.xml"),
    ]
    cache_key = hashlib.sha256("|".join(key_parts).encode("utf-8")).hexdigest()
    cache_root = _cache_base()
    cache_dir = cache_root / cache_key
    cache_xml = cache_dir / "Maker" / "PLC" / "PLC.xml"
    cache_result = cache_dir / "ladview-result.json"

    if cache_xml.is_file() and cache_result.is_file():
        try:
            result = json.loads(cache_result.read_text(encoding="utf-8-sig"))
            if result.get("success"):
                result["xml"] = str(cache_xml)
                result["outputRoot"] = str(cache_dir)
                return cache_xml, result, None
        except Exception:
            pass

    cache_root.mkdir(parents=True, exist_ok=True)
    temp_out = cache_root / (".tmp-" + cache_key + "-" + uuid.uuid4().hex)
    try:
        xml_tmp, result, helper_temp = convert_lad(lad_path, lang, root, out_root=temp_out)
        if helper_temp is not None and Path(helper_temp) != temp_out:
            cleanup_temp(helper_temp)
        result["xml"] = str(cache_xml)
        result["outputRoot"] = str(cache_dir)
        (temp_out / "ladview-result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        try:
            os.replace(str(temp_out), str(cache_dir))
        except OSError:
            # Another process may have completed the same key, or the
            # directory could not be renamed.  Reuse it if valid.
            if cache_xml.is_file() and cache_result.is_file():
                try:
                    cached = json.loads(cache_result.read_text(encoding="utf-8-sig"))
                    cached["xml"] = str(cache_xml)
                    cached["outputRoot"] = str(cache_dir)
                    shutil.rmtree(temp_out, ignore_errors=True)
                    return cache_xml, cached, None
                except Exception:
                    pass
            result["xml"] = str(xml_tmp)
            result["outputRoot"] = str(temp_out)
            return xml_tmp, result, temp_out
        return cache_xml, result, None
    except Exception:
        shutil.rmtree(temp_out, ignore_errors=True)
        raise


def cleanup_temp(path: Optional[Path]) -> None:
    if path is not None:
        shutil.rmtree(Path(path), ignore_errors=True)
