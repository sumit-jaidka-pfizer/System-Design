import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`]*`")
URL_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
DEFINITION = re.compile(r"^\| ([EBALM]\d{2,3}) \|")
HOME_LINE = re.compile(r"^\*\*(?:Practice|Drills|Warm-up|Exercise):\*\*")
ITEM = re.compile(r"\b([EBALM]\d{2,3})\b")
SKIPPED_DIRS = {".git", ".venv", "node_modules"}


def display(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def markdown_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(p for p in sorted(path.rglob("*.md")) if not SKIPPED_DIRS & set(p.parts))
        elif path.suffix == ".md":
            files.append(path)
    return files


def prose_lines(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    in_fence = False
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
        elif not in_fence:
            lines.append((number, line))
    return lines


def slug(heading: str) -> str:
    heading = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    heading = re.sub(r"[`*]", "", heading).strip().lower()
    return re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")


def anchors(path: Path, cache: dict[Path, set[str]]) -> set[str]:
    if path not in cache:
        seen: Counter[str] = Counter()
        for _, line in prose_lines(path.read_text(encoding="utf-8")):
            if match := HEADING.match(line):
                seen[slug(match.group(1))] += 1
        cache[path] = {f"{name}-{n}" if n else name for name, count in seen.items() for n in range(count)}
    return cache[path]


def resolve_exact_case(start: Path, relative: str) -> Path | None:
    # GitHub and case-sensitive file systems reject a link whose case differs from the file on disk.
    current = start
    for part in Path(relative).parts:
        if part == "..":
            current = current.parent
        elif part != ".":
            try:
                if part not in os.listdir(current):
                    return None
            except OSError:
                return None
            current = current / part
    return current


def check_links(files: list[Path]) -> list[str]:
    errors: list[str] = []
    cache: dict[Path, set[str]] = {}
    for file in files:
        for number, line in prose_lines(file.read_text(encoding="utf-8")):
            for target in LINK.findall(INLINE_CODE.sub("", line)):
                target = target.strip("<>")
                if URL_SCHEME.match(target):
                    continue
                path_part, _, fragment = target.partition("#")
                resolved = resolve_exact_case(file.parent, unquote(path_part)) if path_part else file
                where = f"{display(file)}:{number}"
                if resolved is None:
                    errors.append(f"{where}: missing or wrongly cased target {target}")
                elif fragment and resolved.suffix == ".md" and fragment not in anchors(resolved.resolve(), cache):
                    errors.append(f"{where}: no heading for #{fragment} in {display(resolved.resolve())}")
    return errors


def check_practice_homes(plan: Path) -> list[str]:
    text = plan.read_text(encoding="utf-8")
    lines = text.splitlines()
    defined = Counter(match.group(1) for line in lines if (match := DEFINITION.match(line)))
    homes: Counter[str] = Counter()
    for line in lines:
        if HOME_LINE.match(line):
            homes.update(ITEM.findall(line))
    milestones = text.partition("### Milestones")[2].partition("\n### ")[0]
    homes.update(item for item in ITEM.findall(milestones) if item.startswith("M"))
    errors = [f"{display(plan)}: {item} is defined {count} times" for item, count in defined.items() if count != 1]
    errors += [f"{display(plan)}: {item} has {homes[item]} homes" for item in sorted(defined) if homes[item] != 1]
    errors += [f"{display(plan)}: {item} has a home but no definition" for item in sorted(homes) if item not in defined]
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Check relative Markdown links and heading anchors without changing any file.")
    parser.add_argument("paths", nargs="+", type=Path, help="Markdown files or folders to check")
    parser.add_argument("--practice-homes", type=Path, metavar="PLAN", help="also check that each practice item in a track plan has exactly one home")
    args = parser.parse_args()

    files = markdown_files([path.resolve() for path in args.paths])
    errors = check_links(files)
    if args.practice_homes:
        errors += check_practice_homes(args.practice_homes.resolve())

    for error in errors:
        print(error, file=sys.stderr)
    print(f"Checked {len(files)} Markdown files: {len(errors)} problems found.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
