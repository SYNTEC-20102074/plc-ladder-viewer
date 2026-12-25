#!/usr/bin/env python3
"""Command line entry point for the ladder viewer."""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import tempfile
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Optional, Tuple

# Make `python ladview.py` work from any checkout without installation.
TOOL_ROOT = Path(__file__).resolve().parent
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from ladview.convert import ConversionError, cleanup_temp, convert_lad_cached, find_plctool_root, load_config
from ladview.diffing import diff_projects
from ladview.diffing import group_changes
from ladview.html_page import build_error_html, build_html
from ladview.model import parse_project
from ladview.render import render_project
from ladview.mlc_render import render_project_mlcedit
from ladview.raw import RawViewProject, diff_raw_models, load_raw_model, render_raw
from ladview.raw_edit import EditError, apply_edits

# Keep non-ASCII status messages safe on legacy Windows code pages.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _is_xml_file(path: Path) -> bool:
    if path.suffix.lower() == ".xml":
        return True
    try:
        head = path.read_bytes()[:256].lstrip()
    except Exception:
        return False
    if head.startswith(b"\xef\xbb\xbf"):
        head = head[3:]
    return head.startswith(b"<")


def _find_xml_in_dir(path: Path) -> Optional[Path]:
    if path.is_file():
        return path
    for rel in ("Maker/PLC/PLC.xml", "PLC.xml", "Maker/PLC/PLC.xml"):
        p = path / rel
        if p.is_file():
            return p
    return None


def _default_output(open_browser: bool, stem: str) -> Path:
    if open_browser:
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path(tempfile.gettempdir())
        folder = base / "LadViewer"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        return folder / f"{stem}-{stamp}.html"
    return Path.cwd() / f"{stem}.html"


def _open_html(path: Path) -> None:
    try:
        webbrowser.open(path.resolve().as_uri())
    except Exception as exc:
        print(f"Could not open browser: {exc}", file=sys.stderr)


def _load_inputs(
    path: Path,
    *,
    lang: Optional[str],
    plctool_root: Optional[str],
    keep_temp: bool,
) -> Tuple[Path, dict, Optional[Path], list]:
    """Return (xml_path, metadata, temp_dir, warnings)."""
    path = path.resolve()
    if not path.exists():
        raise ConversionError("Input file does not exist: " + str(path))
    if path.is_dir():
        found = _find_xml_in_dir(path)
        if found is None:
            raise ConversionError("No Maker/PLC/PLC.xml found in directory: " + str(path))
        path = found

    if _is_xml_file(path):
        return path, {"source": str(path), "language": lang or ""}, None, []

    if path.suffix.lower() != ".lad":
        raise ConversionError("Unsupported input (expected .lad or V12 PLC.xml): " + str(path))

    effective_lang = lang or load_config().get("lang") or "CHT"
    xml, result, temp = convert_lad_cached(path, effective_lang, plctool_root)
    if not keep_temp:
        # The XML and resources are read now; cleanup is deferred to the caller.
        pass
    return xml, result, temp, result.get("errors", [])


def _render_view(args) -> int:
    warnings = []
    temps: List[Path] = []
    try:
        cfg = load_config()
        requested_theme = (getattr(args, "theme", None) or cfg.get("theme") or "modern").lower()
        if requested_theme == "mlcedit" and Path(args.input).suffix.lower() == ".lad":
            try:
                model = load_raw_model(args.input, cfg=cfg)
                svg, layout = render_raw(model)
                out = Path(args.out).resolve() if args.out else _default_output(args.open, Path(args.input).stem + ".ladder")
                out.parent.mkdir(parents=True, exist_ok=True)
                label = Path(args.input).name
                lang = args.lang or cfg.get("lang") or "CHT"
                subtitle = f"{Path(args.input).resolve()} · {lang}"
                html = build_html(
                    title="PLC 梯形图可视化",
                    subtitle=subtitle,
                    svg_old=svg,
                    old_label=label,
                    old_layout=layout,
                    old_project=RawViewProject(model),
                    show_sections=True,
                    theme="mlcedit",
                )
                out.write_text(html, encoding="utf-8")
                print(f"Ladder view -> {out}")
                if args.open:
                    _open_html(out)
                return 0
            except Exception:
                # .lad + mlcedit must use MLCEdit's raw model.  Falling back
                # to V12 silently produced the wrong geometry (gaps after
                # function blocks, synthetic FEND row numbering, 20-char
                # comments) and also got cached by the desktop shell.
                raise
        xml, meta, temp, warnings = _load_inputs(
            Path(args.input),
            lang=args.lang,
            plctool_root=args.plctool_root,
            keep_temp=args.keep_temp,
        )
        if temp is not None:
            temps.append(temp)
        project = parse_project(xml, args.lang or meta.get("language") or None)
        cfg = load_config()
        theme = (getattr(args, "theme", None) or cfg.get("theme") or "modern").lower()
        try:
            wire_drop = float(cfg.get("diff_wire_drop", 0.0))
        except (TypeError, ValueError):
            wire_drop = 0.0
        if theme == "mlcedit":
            svg, layout = render_project_mlcedit(project, show_grid=False, wire_drop=wire_drop)
        else:
            theme = "modern"
            svg, layout = render_project(project, show_grid=True)
        out = Path(args.out).resolve() if args.out else _default_output(args.open, Path(args.input).stem + ".ladder")
        out.parent.mkdir(parents=True, exist_ok=True)
        label = Path(args.input).name
        subtitle = f"{Path(args.input).resolve()} · {project.resources.language or args.lang or 'CHT'}"
        html = build_html(
            title="PLC 梯形图可视化",
            subtitle=subtitle,
            svg_old=svg,
            old_label=label,
            old_layout=layout,
            warnings=warnings,
            old_project=project,
            show_sections=True,
            theme=theme,
        )
        out.write_text(html, encoding="utf-8")
        print(f"Ladder view -> {out}")
        if args.open:
            _open_html(out)
        return 0
    except Exception as exc:
        msg = str(exc)
        print("ladview: " + msg, file=sys.stderr)
        if args.open:
            out = Path(args.out).resolve() if args.out else _default_output(True, "ladview-error")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(build_error_html("PLC 梯形图可视化失败", msg), encoding="utf-8")
            _open_html(out)
        return 1
    finally:
        if not getattr(args, "keep_temp", False):
            for t in temps:
                cleanup_temp(t)


def _render_diff(args) -> int:
    temps: List[Path] = []
    all_warnings = []
    try:
        cfg = load_config()
        requested_theme = (getattr(args, "theme", None) or cfg.get("theme") or "modern").lower()
        if (requested_theme == "mlcedit" and Path(args.old).suffix.lower() == ".lad"
                and Path(args.new).suffix.lower() == ".lad"):
            try:
                with ThreadPoolExecutor(max_workers=2) as raw_pool:
                    old_future = raw_pool.submit(load_raw_model, args.old, cfg=cfg)
                    new_future = raw_pool.submit(load_raw_model, args.new, cfg=cfg)
                    old_model = old_future.result()
                    new_model = new_future.result()
                raw_diff = diff_raw_models(old_model, new_model)
                old_svg, old_layout = render_raw(old_model, diff=raw_diff, side="old")
                new_svg, new_layout = render_raw(new_model, diff=raw_diff, side="new")
                out = Path(args.out).resolve() if args.out else _default_output(args.open, "ladder-diff")
                out.parent.mkdir(parents=True, exist_ok=True)

                def base_of(p: str) -> str:
                    return Path(p).name or p

                lang = args.lang or cfg.get("lang") or "CHT"
                subtitle = getattr(args, "subtitle", None) or (
                    f"{Path(args.old).resolve()} → {Path(args.new).resolve()} · {lang}"
                )
                old_label = getattr(args, "old_label", None) or base_of(args.old)
                new_label = getattr(args, "new_label", None) or base_of(args.new)
                html = build_html(
                    title="PLC 梯形图对比",
                    subtitle=subtitle,
                    svg_old=old_svg,
                    svg_new=new_svg,
                    old_label=old_label,
                    new_label=new_label,
                    old_layout=old_layout,
                    new_layout=new_layout,
                    diff=raw_diff,
                    theme="mlcedit",
                    embedded=getattr(args, "embedded", False),
                )
                out.write_text(html, encoding="utf-8")
                print(f"Ladder diff ({len(raw_diff.changes)} changes) -> {out}")
                if args.open:
                    _open_html(out)
                return 0
            except Exception:
                # See _render_view: do not silently substitute V12 geometry.
                raise
        # Convert the two sides in parallel.  Each PLC_Switch invocation costs
        # roughly a second of process/assembly startup, so running old and new
        # together is close to a 2x wall-clock win on a cold cache.
        with ThreadPoolExecutor(max_workers=2) as pool:
            old_future = pool.submit(
                _load_inputs, Path(args.old), lang=args.lang,
                plctool_root=args.plctool_root, keep_temp=args.keep_temp
            )
            new_future = pool.submit(
                _load_inputs, Path(args.new), lang=args.lang,
                plctool_root=args.plctool_root, keep_temp=args.keep_temp
            )
            try:
                old_xml, old_meta, old_temp, old_warnings = old_future.result()
                new_xml, new_meta, new_temp, new_warnings = new_future.result()
            except Exception:
                # Keep any already-created temporary tree from leaking if the
                # other side failed.
                for future in (old_future, new_future):
                    try:
                        loaded = future.result()
                        if loaded[2] is not None:
                            temps.append(loaded[2])
                    except Exception:
                        pass
                raise
        for t in (old_temp, new_temp):
            if t is not None:
                temps.append(t)
        # Keep warning stage labels from the helper, but present them per side.
        for w in old_warnings:
            w = dict(w)
            w["stage"] = "旧版本 " + str(w.get("stage", ""))
            all_warnings.append(w)
        for w in new_warnings:
            w = dict(w)
            w["stage"] = "新版本 " + str(w.get("stage", ""))
            all_warnings.append(w)

        old_project = parse_project(old_xml, args.lang or old_meta.get("language") or None)
        new_project = parse_project(new_xml, args.lang or new_meta.get("language") or None)
        diff = diff_projects(old_project, new_project)
        cfg = load_config()
        theme = (getattr(args, "theme", None) or cfg.get("theme") or "modern").lower()
        try:
            wire_drop = float(cfg.get("diff_wire_drop", 0.0))
        except (TypeError, ValueError):
            wire_drop = 0.0
        if theme == "mlcedit":
            old_svg, old_layout = render_project_mlcedit(old_project, diff=diff, side="old", show_grid=False, wire_drop=wire_drop)
            new_svg, new_layout = render_project_mlcedit(new_project, diff=diff, side="new", show_grid=False, wire_drop=wire_drop)
        else:
            theme = "modern"
            old_svg, old_layout = render_project(old_project, diff=diff, side="old", show_grid=True)
            new_svg, new_layout = render_project(new_project, diff=diff, side="new", show_grid=True)

        out = Path(args.out).resolve() if args.out else _default_output(args.open, "ladder-diff")
        out.parent.mkdir(parents=True, exist_ok=True)

        def base_of(p: str) -> str:
            return Path(p).name or p

        default_subtitle = (
            f"{Path(args.old).resolve()} → {Path(args.new).resolve()} · "
            f"{new_project.resources.language or args.lang or 'CHT'}"
        )
        subtitle = getattr(args, "subtitle", None) or default_subtitle
        old_label = getattr(args, "old_label", None) or base_of(args.old)
        new_label = getattr(args, "new_label", None) or base_of(args.new)
        html = build_html(
            title="PLC 梯形图对比",
            subtitle=subtitle,
            svg_old=old_svg,
            svg_new=new_svg,
            old_label=old_label,
            new_label=new_label,
            old_layout=old_layout,
            new_layout=new_layout,
            diff=diff,
            warnings=all_warnings,
            old_project=old_project,
            new_project=new_project,
            theme=theme,
            embedded=getattr(args, "embedded", False),
        )
        out.write_text(html, encoding="utf-8")
        changed = len(group_changes(diff.changes))
        print(f"Ladder diff ({changed} change groups, {len(diff.changes)} rows) -> {out}")
        if args.open:
            _open_html(out)
        return 0
    except Exception as exc:
        msg = str(exc)
        print("ladview: " + msg, file=sys.stderr)
        if args.open:
            out = Path(args.out).resolve() if args.out else _default_output(True, "ladview-error")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(build_error_html("PLC 梯形图对比失败", msg), encoding="utf-8")
            _open_html(out)
        return 1
    finally:
        if not getattr(args, "keep_temp", False):
            for t in temps:
                cleanup_temp(t)


def _apply_edits(args) -> int:
    try:
        if Path(args.old).suffix.lower() != ".lad" or Path(args.new).suffix.lower() != ".lad":
            raise EditError("编辑功能目前只支持两个 .lad 输入")
        cfg = load_config()
        edits_doc = json.loads(Path(args.edits).read_text(encoding="utf-8-sig"))
        edits = edits_doc.get("edits", edits_doc) if isinstance(edits_doc, dict) else edits_doc
        result = apply_edits(old_path=args.old, new_path=args.new, edits=edits, cfg=cfg)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print("ladview: " + str(exc), file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ladview",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Render a Syntec PLC ladder program and visually diff two versions.",
        epilog="""examples:
  python ladview.py view cnc.lad --plctool-root D:\\tools\\plctool-2.0.0 --open
  python ladview.py diff old.lad new.lad --open
  python ladview.py diff old.lad new.lad -o diff.html
  python ladview.py view D:\\proj\\OpenPLC --open

A .lad input is first converted with plctool's PLC_Switch into a temporary
V12 project tree, then rendered. A V12 PLC.xml or OpenPLC project directory
can be passed directly and is rendered without conversion.""",
    )
    sub = p.add_subparsers(dest="command", required=True)

    v = sub.add_parser("view", help="render one ladder program")
    v.add_argument("input", help=".lad file, V12 PLC.xml, or OpenPLC project directory")
    v.add_argument("-o", "--out", help="output HTML file (default: next to cwd or cache with --open)")
    v.add_argument("--lang", choices=["CHT", "CHS"], help="ladder text encoding (default CHT)")
    v.add_argument("--plctool-root", help="directory that contains plctool's bin/ and res/")
    v.add_argument("--open", action="store_true", help="open the HTML in the default browser")
    v.add_argument("--keep-temp", action="store_true", help="keep converted temporary project trees")
    v.add_argument("--theme", choices=["modern", "mlcedit"], help="drawing style (default: config theme, else modern)")
    v.set_defaults(func=_render_view)

    d = sub.add_parser("diff", help="compare two ladder programs visually")
    d.add_argument("old", help="old .lad / V12 PLC.xml / OpenPLC directory")
    d.add_argument("new", help="new .lad / V12 PLC.xml / OpenPLC directory")
    d.add_argument("-o", "--out", help="output HTML file")
    d.add_argument("--lang", choices=["CHT", "CHS"], help="ladder text encoding (default CHT)")
    d.add_argument("--plctool-root", help="directory that contains plctool's bin/ and res/")
    d.add_argument("--open", action="store_true", help="open the HTML in the default browser")
    d.add_argument("--keep-temp", action="store_true", help="keep converted temporary project trees")
    d.add_argument("--theme", choices=["modern", "mlcedit"], help="drawing style (default: config theme, else modern)")
    d.add_argument("--old-label", help="pane label for the old version (default: file name)")
    d.add_argument("--new-label", help="pane label for the new version (default: file name)")
    d.add_argument("--subtitle", help="override the page subtitle")
    d.add_argument("--embedded", action="store_true", help="hide duplicate page title (desktop shell mode)")
    d.set_defaults(func=_render_diff)

    e = sub.add_parser("edit", help="apply simple edits to the right/new .lad (MLCEdit raw mode)")
    e.add_argument("old", help="old .lad used as the left-side source")
    e.add_argument("new", help="new .lad to modify in place")
    e.add_argument("--edits", required=True, help="JSON file with edits list")
    e.set_defaults(func=_apply_edits)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
