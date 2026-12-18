#!/usr/bin/env python3
"""Validate PATCHES.yaml against the actual fork diff.

This gate keeps the fork's patch manifest honest:
  * required metadata and patch fields are present;
  * every changed file between ``base_commit`` and ``HEAD`` is registered;
  * every registered file exists and is actually changed;
  * patch ids and file ownership are not duplicated;
  * regression test entries point at existing files.

Uses only the Python standard library so it runs in the lightweight CI job
without installing PyYAML. Supports the restricted YAML subset used by the
root PATCHES.yaml (top-level scalars, list of mappings, scalar lists).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT_DEFAULT = Path(__file__).resolve().parents[2]
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REQUIRED_TOP = ("upstream", "base_tag", "base_commit", "merge_base", "release")
REQUIRED_PATCH = ("id", "commits", "files", "why", "regression_tests", "upstream_pr", "remove_when")


class ManifestError(ValueError):
    """PATCHES.yaml is malformed or out of sync with the diff."""


def _scalar(raw: str):
    raw = raw.strip()
    if raw in ("", "null", "~"):
        return None
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw.startswith('"') and raw.endswith('"'):
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise ManifestError(f"invalid double-quoted YAML scalar: {raw}") from exc
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1].replace("''", "'")
    return raw


def parse_manifest(text: str) -> dict:
    """Parse the PATCHES.yaml subset without a third-party YAML dependency."""
    data: dict = {}
    in_patches = False
    current_patch: dict | None = None
    current_list_key: str | None = None

    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ManifestError(f"line {lineno}: tabs are not supported")
        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()

        if indent == 0:
            if ":" not in stripped:
                raise ManifestError(f"line {lineno}: expected key: value")
            key, rest = stripped.split(":", 1)
            key, rest = key.strip(), rest.strip()
            current_patch = None
            current_list_key = None
            if key == "patches" and not rest:
                in_patches = True
                data["patches"] = []
            else:
                in_patches = False
                data[key] = _scalar(rest)
            continue

        if indent == 2 and stripped.startswith("- "):
            if not in_patches:
                raise ManifestError(f"line {lineno}: list item outside patches")
            current_patch = {}
            current_list_key = None
            data["patches"].append(current_patch)
            item = stripped[2:]
            if ":" not in item:
                raise ManifestError(f"line {lineno}: expected patch field")
            key, rest = item.split(":", 1)
            key, rest = key.strip(), rest.strip()
            if rest:
                current_patch[key] = _scalar(rest)
            else:
                current_patch[key] = []
                current_list_key = key
            continue

        if indent == 4 and current_patch is not None and not stripped.startswith("- "):
            if ":" not in stripped:
                raise ManifestError(f"line {lineno}: expected patch field")
            key, rest = stripped.split(":", 1)
            key, rest = key.strip(), rest.strip()
            if rest:
                current_patch[key] = _scalar(rest)
                current_list_key = None
            else:
                current_patch[key] = []
                current_list_key = key
            continue

        if indent == 6 and current_patch is not None and stripped.startswith("- "):
            if not current_list_key:
                raise ManifestError(f"line {lineno}: unexpected list item")
            current_patch[current_list_key].append(_scalar(stripped[2:]))
            continue

        raise ManifestError(f"line {lineno}: unexpected indentation or syntax: {stripped!r}")

    return data


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ManifestError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def changed_files(root: Path, base_commit: str) -> set[str]:
    # Compare base_commit against the working tree (staged + unstaged). In CI
    # the working tree is the committed HEAD, so this covers the full PR diff;
    # locally it also catches uncommitted edits before committing.
    out = _git(root, "diff", "--name-only", base_commit, "--")
    return {line.strip() for line in out.splitlines() if line.strip()}


def validate_manifest(
    data: dict,
    root: Path,
    diff_files: set[str] | None = None,
    *,
    check_diff: bool = True,
) -> list[str]:
    errors: list[str] = []

    for key in REQUIRED_TOP:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"missing or empty top-level field: {key}")

    base_commit = data.get("base_commit") or ""
    if not SHA_RE.fullmatch(base_commit):
        errors.append(f"base_commit must be a 40-char lowercase SHA, got {base_commit!r}")
    merge_base = data.get("merge_base") or ""
    if merge_base and not SHA_RE.fullmatch(merge_base):
        errors.append(f"merge_base must be a 40-char lowercase SHA, got {merge_base!r}")
    if base_commit and merge_base and base_commit != merge_base:
        errors.append("base_commit and merge_base differ; record the actual upstream merge-base")
    base_tag = data.get("base_tag") or ""
    if base_commit and base_tag:
        if not re.fullmatch(r"[0-9a-f]{7,40}", base_tag) and base_commit.startswith(base_tag):
            pass
        elif not base_commit.startswith(base_tag):
            # A named tag is allowed as long as git can resolve it to base_commit.
            if root and (root / ".git").exists():
                try:
                    resolved = _git(root, "rev-parse", f"{base_tag}^{{commit}}").strip()
                except ManifestError:
                    resolved = ""
                if resolved != base_commit:
                    errors.append(f"base_tag {base_tag!r} does not resolve to base_commit {base_commit}")
            else:
                errors.append(f"base_tag {base_tag!r} does not match base_commit {base_commit}")

    patches = data.get("patches")
    if not isinstance(patches, list) or not patches:
        errors.append("patches must be a non-empty list")
        return errors

    seen_ids: set[str] = set()
    file_owner: dict[str, str] = {}
    listed_files: set[str] = set()

    for index, patch in enumerate(patches):
        label = f"patches[{index}]"
        if not isinstance(patch, dict):
            errors.append(f"{label}: must be a mapping")
            continue
        for key in REQUIRED_PATCH:
            if key not in patch:
                errors.append(f"{label}: missing field {key}")
        patch_id = patch.get("id")
        if not isinstance(patch_id, str) or not ID_RE.fullmatch(patch_id):
            errors.append(f"{label}: invalid id {patch_id!r}")
        else:
            label = f"patch {patch_id!r}"
            if patch_id in seen_ids:
                errors.append(f"{label}: duplicate id")
            seen_ids.add(patch_id)

        commits = patch.get("commits")
        if not isinstance(commits, str) or not commits.strip():
            errors.append(f"{label}: commits must be a non-empty string")

        files = patch.get("files")
        if not isinstance(files, list) or not files:
            errors.append(f"{label}: files must be a non-empty list")
            files = []
        for file_path in files:
            if not isinstance(file_path, str) or not file_path.strip():
                errors.append(f"{label}: invalid file entry {file_path!r}")
                continue
            if file_path.startswith("/") or ".." in Path(file_path).parts:
                errors.append(f"{label}: file path must be repository-relative: {file_path}")
                continue
            if not (root / file_path).is_file():
                errors.append(f"{label}: listed file does not exist: {file_path}")
            if file_path in file_owner:
                errors.append(
                    f"{label}: file {file_path} already owned by patch {file_owner[file_path]!r}"
                )
            else:
                file_owner[file_path] = str(patch_id)
            listed_files.add(file_path)

        regressions = patch.get("regression_tests")
        if not isinstance(regressions, list) or not regressions:
            errors.append(f"{label}: regression_tests must be a non-empty list")
        else:
            for test_path in regressions:
                if not isinstance(test_path, str) or not test_path.strip():
                    errors.append(f"{label}: invalid regression test {test_path!r}")
                elif not (root / test_path).is_file():
                    errors.append(f"{label}: regression test does not exist: {test_path}")

        for key in ("why", "remove_when"):
            value = patch.get(key)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{label}: {key} must be a non-empty string")
        if "upstream_pr" not in patch:
            errors.append(f"{label}: missing field upstream_pr")

    if check_diff and base_commit and SHA_RE.fullmatch(base_commit):
        try:
            _git(root, "cat-file", "-e", f"{base_commit}^{{commit}}")
            _git(root, "merge-base", "--is-ancestor", base_commit, "HEAD")
            if diff_files is None:
                diff_files = changed_files(root, base_commit)
        except ManifestError as exc:
            errors.append(str(exc))
            diff_files = None

        if diff_files is not None:
            unregistered = sorted(diff_files - listed_files)
            if unregistered:
                errors.append(
                    "changed files not registered in PATCHES.yaml: " + ", ".join(unregistered)
                )
            stale = sorted(listed_files - diff_files)
            if stale:
                errors.append(
                    "PATCHES.yaml lists files unchanged since base_commit: " + ", ".join(stale)
                )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT_DEFAULT, help="repository root")
    parser.add_argument("--manifest", type=Path, default=None, help="PATCHES.yaml path")
    parser.add_argument("--skip-diff", action="store_true", help="validate structure only")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    manifest_path = args.manifest or (root / "PATCHES.yaml")
    try:
        data = parse_manifest(manifest_path.read_text(encoding="utf-8"))
        errors = validate_manifest(data, root, check_diff=not args.skip_diff)
    except (OSError, ManifestError) as exc:
        print(f"PATCHES validation failed: {exc}", file=sys.stderr)
        return 2

    if errors:
        print("PATCHES validation failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(
        f"PATCHES validation OK: {len(data.get('patches', []))} patches, "
        f"{sum(len(p.get('files', [])) for p in data.get('patches', []))} files"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())