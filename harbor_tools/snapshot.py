"""Freeze a Harbor dataset and record the hashes of its task files."""

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--task", action="append", help="Task directory name. Repeat to select tasks.")
    parser.add_argument("--codex-image", help="Local image that supplies the pinned Codex tools and ripgrep.")
    args = parser.parse_args()
    origin = args.source.resolve(strict=True)
    output = args.destination.resolve()
    if output.is_relative_to(origin) or output.exists():
        parser.error("destination must be new and outside the source dataset")
    if args.codex_image and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]*", args.codex_image):
        parser.error("invalid Codex image reference")

    tasks = sorted(path.name for path in origin.iterdir() if (path / "task.toml").is_file())
    if args.task:
        missing = set(args.task).difference(tasks)
        if missing:
            parser.error(f"task not found: {', '.join(sorted(missing))}")
        tasks = sorted(set(args.task))
    if not tasks:
        parser.error("no Harbor tasks found")

    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.log", ".pytest_cache")
    for task in tasks:
        task_directory = origin / task
        if task_directory.is_symlink() or any(path.is_symlink() for path in task_directory.rglob("*")):
            parser.error(f"task contains a symlink: {task}")
    output.mkdir(parents=True)
    for task in tasks:
        shutil.copytree(origin / task, output / task, ignore=ignore)
        if args.codex_image:
            dockerfile = output / task / "environment" / "Dockerfile"
            content = dockerfile.read_text(encoding="utf-8")
            setup = "\n".join(
                f"COPY --from={args.codex_image} {binaries} /usr/local/bin/"
                for binaries in (
                    "/usr/local/bin/codex /usr/local/bin/rg",
                    "/usr/local/bin/codex-code-mode-host /usr/local/bin/codex-exec-server",
                )
            )
            if not re.search(r"(?m)^FROM [^\n]+$", content):
                parser.error(f"no FROM instruction in {dockerfile}")
            dockerfile.write_text(f"{content.rstrip()}\n{setup}\n", encoding="utf-8", newline="\n")

    for filename in (".gitattributes",):
        if (origin / filename).is_file():
            shutil.copyfile(origin / filename, output / filename)
    manifest = {
        "tasks": tasks,
        "codex_image": args.codex_image,
        "sha256": {
            path.relative_to(output).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(output.rglob("*"))
            if path.is_file()
        },
    }
    manifest_path = output.with_name(f"{output.name}-manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(manifest_path)


if __name__ == "__main__":
    main()
