"""Check OKF frontmatter, index coverage and local references; not semantic correctness."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, unquote

LINK = re.compile(r"\[[^\]\n]+\]\(([^\s)]+)\)")
FIELD = re.compile(r"^(type|title|description):\s*(.+?)\s*$", re.M)


def check(root: Path) -> list[str]:
    root = root.resolve()
    folder = root / "agents-output" / "capabilities"
    index = folder / "index.md"
    decisions = root / "agents-output" / "decisions"
    errors: list[str] = []

    def relative(target: Path) -> str:
        try:
            return str(target.relative_to(root))
        except ValueError:
            return str(target)

    def reference(base: Path, raw: str, source: Path) -> Path | None:
        parsed = urlsplit(raw)
        if parsed.scheme or parsed.netloc or not parsed.path:
            return None
        target = (base / unquote(parsed.path)).resolve()
        if not target.is_relative_to(root):
            errors.append(f"{relative(source)}: reference outside repo: {raw}")
        elif not target.exists():
            errors.append(f"{relative(source)}: missing reference: {raw}")
        return target

    if not index.is_file():
        return ["Missing capability index"]
    cards = set(folder.glob("*.md")) - {index}
    if not cards:
        errors.append("No capability cards")
    indexed: set[Path] = set()
    for source in [index, *sorted(cards), *sorted(decisions.glob("*.md"))]:
        body = source.read_text(encoding="utf-8")
        for raw in LINK.findall(body):
            target = reference(source.parent, raw, source)
            if source == index and target in cards:
                indexed.add(target)
        if source not in cards:
            continue
        pieces = body.split("---", 2)
        if len(pieces) != 3 or pieces[0].strip():
            errors.append(f"{relative(source)}: missing YAML frontmatter")
            continue
        fields = FIELD.findall(pieces[1])
        mapping = {k: v.strip("'\u0022") for k, v in fields}
        if len(fields) != 3 or set(mapping) != {"type", "title", "description"} or mapping.get("type") != "Capability" or not all(mapping.values()):
            errors.append(f"{relative(source)}: invalid capability fields")
        marker = re.search(r"^# Open these files\s*$([\s\S]*?)(?=^# |\Z)", body, flags=re.M)
        if not marker:
            errors.append(f"{relative(source)}: missing Open these files")
            continue
        refs = re.findall(r"^- `([^`]+)`\s*$", marker.group(1), flags=re.M)
        if not refs:
            errors.append(f"{relative(source)}: no source references")
        for raw in refs:
            reference(root, raw, source)
    for orphan in sorted(cards - indexed):
        errors.append(f"{relative(orphan)}: not listed in capability index")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = check(args.root)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Capability index, required fields, and local references passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
