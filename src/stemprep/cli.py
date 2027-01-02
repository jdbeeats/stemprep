"""Command line: `stemprep check FOLDER` and `stemprep prep FOLDER`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .hints import parse_key
from .report import facts, issue_lines, to_json, to_markdown
from .session import SEVERITIES, Session, scan, write


def _bpm(text: str) -> float:
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = 0
    if not 20 <= value <= 400:
        raise argparse.ArgumentTypeError(f"{text!r} is not a BPM between 20 and 400")
    return value


def _key(text: str) -> str:
    try:
        return parse_key(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stemprep", description="Check, rename and sort stems before mixing."
    )
    parser.add_argument("--version", action="version", version=f"stemprep {__version__}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("folder", type=Path, help="folder with the exported stems")
    common.add_argument("--title", help="session title (default: folder name)")
    common.add_argument("--bpm", type=_bpm, help="the BPM, if you know it")
    common.add_argument("--key", type=_key, help="the key, for example Am or 'F# minor'")
    common.add_argument(
        "--silence-db", type=float, default=-60.0, metavar="DB",
        help="a track counts as silent when its peak is below this (default: -60)",
    )
    common.add_argument(
        "--no-estimate", action="store_true", help="do not estimate missing BPM and key"
    )

    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check", parents=[common], help="list problems without writing anything"
    )
    check.add_argument("--json", action="store_true", help="print the full result as JSON")
    prep = commands.add_parser(
        "prep", parents=[common], help="copy the stems into a clean, sorted folder"
    )
    prep.add_argument("-o", "--output", type=Path, help="output folder (default: next to the input)")
    prep.add_argument("--dry-run", action="store_true", help="show the new names, write nothing")
    return parser


def _print_summary(session: Session) -> None:
    print(f"\n{session.title}")
    for name, value in facts(session):
        print(f"  {name + ':':<13}{value}")
    for severity in SEVERITIES:
        lines = issue_lines(session, severity)
        if lines:
            print(f"\n{severity.upper()} ({len(lines)})")
            for line in lines:
                print(f"  {line}")
    if not session.issues:
        print("\nNo problems found.")


def main(argv: list[str] | None = None) -> int:
    # File names can hold characters that an old Windows console cannot print.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    if not args.folder.is_dir():
        print(f"stemprep: {args.folder} is not a folder", file=sys.stderr)
        return 2

    session = scan(
        args.folder,
        title=args.title,
        bpm=args.bpm,
        key=args.key,
        silence_db=args.silence_db,
        estimate=not args.no_estimate,
        progress=lambda text: print(text, file=sys.stderr),
    )

    if args.command == "check":
        if args.json:
            print(to_json(session))
        else:
            _print_summary(session)
        return 1 if session.has_problems else 0

    _print_summary(session)
    if not session.readable:
        return 2

    output = args.output or session.folder.parent / f"{session.folder_name}_prepped"
    print("\nNEW NAMES")
    for stem in sorted(session.readable, key=lambda s: s.target):
        print(f"  {stem.source}  ->  {stem.target}")
    if args.dry_run:
        print(f"\nDry run, nothing written. Output would be {output}")
        return 0
    try:
        write(session, output)
        (output / "session_report.md").write_text(to_markdown(session), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"stemprep: {error}", file=sys.stderr)
        return 2
    print(f"\nDone. Originals unchanged, copies are in {output}")
    return 0
