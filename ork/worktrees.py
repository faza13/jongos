"""Prepare and inspect detached local worktrees. The caller owns locking and grants."""

import os
import re
import stat
import subprocess
from pathlib import Path


def _git(root: Path, *args: str) -> bytes:
    # Do not inherit a different index, repository or worktree from a Git caller.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    try:
        return subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "--no-replace-objects",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-c",
                "core.fsmonitor=false",
                *args,
            ],
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
        ).stdout
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"git {args[0]} failed: {os.fsdecode(exc.stderr).strip()}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot run git in {root}: {exc}") from exc


def _mode(path: Path) -> int | None:
    """Inspect each component from the filesystem root, stopping at a link."""
    if not isinstance(path, Path) or ".." in path.parts:
        raise ValueError(f"Invalid path: {path}")
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        try:
            mode = part.lstat().st_mode
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ValueError(f"Cannot inspect {part}: {exc}") from exc
        if stat.S_ISLNK(mode):
            raise ValueError(f"Symlink is not allowed: {part}")
        if part != path and not stat.S_ISDIR(mode):
            raise ValueError(f"Not a directory: {part}")
    return mode


def _scope(base_sha: str, paths: list[str]) -> set[str]:
    if not isinstance(base_sha, str) or not re.fullmatch(
        r"[0-9a-f]{40}(?:[0-9a-f]{24})?", base_sha
    ):
        raise ValueError("Expected a full Git commit ID")
    if not isinstance(paths, list) or not paths:
        raise ValueError("Expected a nonempty list of file paths")
    for name in paths:
        if (
            not isinstance(name, str)
            or not name.strip()
            or re.search(r"[\x00-\x1f\\:*?\[\]]", name)
            or any(p.casefold() in {"", ".", "..", ".git"} for p in name.split("/"))
        ):
            raise ValueError(f"Expected an exact relative file path: {name!r}")
    return set(paths)


def _check_file(root: Path, name: str) -> None:
    mode = _mode(root / name)
    if mode is not None and not stat.S_ISREG(mode):
        raise ValueError(f"Not a regular file: {name}")


def _head(root: Path) -> tuple[str, bool]:
    if _mode(root) is None or _mode(root / ".git") is None:
        raise ValueError("Expected a Git worktree root")
    info = _git(root, "rev-parse", "--show-toplevel", "HEAD", "--symbolic-full-name", "HEAD")
    top, sha, ref = info.removesuffix(b"\n").rsplit(b"\n", 2)
    if Path(os.fsdecode(top)) != root.absolute():
        raise ValueError("Expected a Git worktree root")
    return sha.decode("ascii"), ref == b"HEAD"


def _changes(root: Path, *, include_ignored: bool = False) -> set[str]:
    # With rename detection off Git lists both endpoints as independent paths.
    output = _git(
        root,
        "status",
        "--porcelain=v1",
        "-z",
        "--no-renames",
        "--untracked-files=all",
        "--ignore-submodules=none",
        "--ignored=traditional" if include_ignored else "--ignored=no",
    )
    return {os.fsdecode(row[3:]) for row in output.split(b"\0") if row}


def _indexed_links(root: Path) -> set[str]:
    # A staged link can be hidden by replacing it with a regular file on disk.
    rows = _git(root, "ls-files", "--stage", "-z").split(b"\0")
    return {os.fsdecode(row.split(b"\t", 1)[1]) for row in rows if row.startswith(b"120000 ")}


def prepare(root: Path, base_sha: str, paths: list[str], destination: Path) -> Path:
    """Create a fresh detached checkout at the original's exact clean HEAD."""
    approved = _scope(base_sha, paths)
    if _head(root)[0] != base_sha:
        raise ValueError("Base commit does not match HEAD")
    if _mode(destination) is not None or destination.absolute().is_relative_to(root.absolute()):
        raise ValueError("Destination must be absent and outside the original worktree")
    for name in approved:
        _check_file(root, name)
    if _changes(root):
        raise ValueError("Original worktree is dirty")
    if _indexed_links(root):
        raise ValueError("Tracked symlinks are not allowed")

    _git(root, "worktree", "add", "--detach", "--", str(destination.absolute()), base_sha)
    if _head(destination) != (base_sha, True):
        raise ValueError("New checkout is not detached at the requested commit")
    return destination


def verify_changes(checkout: Path, base_sha: str, paths: list[str]) -> dict:
    """Report every changed path and any scope, file type or HEAD violations."""
    approved = _scope(base_sha, paths)
    head, detached = _head(checkout)
    changed = _changes(checkout, include_ignored=True)
    if head != base_sha:
        committed = _git(
            checkout,
            "diff",
            "--name-only",
            "-z",
            "--no-renames",
            "--no-ext-diff",
            base_sha,
            head,
            "--",
        )
        changed.update(os.fsdecode(p) for p in committed.split(b"\0") if p)
    violations = (changed - approved) | _indexed_links(checkout)
    for name in approved:
        try:
            _check_file(checkout, name)
        except ValueError:
            violations.add(name)
    if head != base_sha or not detached:
        violations.add("HEAD changed or attached")
    return {
        "ok": not violations,
        "changed_files": sorted(changed),
        "violations": sorted(violations),
    }
