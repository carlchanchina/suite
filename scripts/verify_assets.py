#!/usr/bin/env python3
"""Fail a Frappe/Suite deploy before it can ship a white screen.

Every "/studio is blank" / "Desk has no CSS" incident in Nov 2026 had the same
shape: ``sites/assets/assets.json`` (or ``apps/suite/suite/www/suite.html``)
pointed at hashed files that no longer existed on disk. Causes seen in the
wild:

  1. A build was interrupted after re-hashing bundles but before rewriting
     assets.json (02:03 incident).
  2. A partial ``pilot build --apps ...`` re-hashed CSS while assets.json kept
     the old hash (15:35 incident).
  3. The SPA shell was left at an older revision and referenced a deleted
     ``index-*.js`` while the frontend build had moved on.

This script checks the *contract* between the index and the files, not just
whether a build command exited 0. Run it:

  * after every asset build (``scripts/build_and_verify.sh`` does this), and
  * before switching a candidate symlink / declaring a deploy done, and
  * optionally with ``--url`` to verify what a browser would actually get.

Exit codes: 0 = safe, 1 = broken (or WARN with --strict), 2 = bad invocation.
No third-party dependencies; Python 3.9+; safe to run inside the bench container.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urlparse

HASHED_FILE = re.compile(r"\.[A-Z0-9]{8}\.(js|css)$", re.IGNORECASE)
ASSET_REF = re.compile(r"""(?:src|href)=["']([^"']*?/assets/[^"']+)["']""")
MAIN_ENTRY = re.compile(r"/index-[A-Za-z0-9_-]+\.js$")


class Report:
    def __init__(self) -> None:
        self.findings: list[dict] = []
        self.ok = 0

    def add(self, level: str, code: str, message: str, **extra) -> None:
        self.findings.append({"level": level, "code": code, "message": message, **extra})

    def passed(self) -> None:
        self.ok += 1

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f["level"] == level)


def detect_bench(explicit: str | None) -> Path:
    start = Path(explicit or os.environ.get("FRAPPE_BENCH") or os.getcwd()).expanduser().resolve()
    for cand in (start, *start.parents):
        if (cand / "sites" / "assets" / "assets.json").is_file() and (cand / "apps").is_dir():
            return cand
    raise SystemExit(
        f"ERROR: not a Frappe bench (no sites/assets/assets.json found from {start}). "
        "Pass --bench /path/to/bench or set FRAPPE_BENCH."
    )


def guess_site(bench: Path) -> str:
    sites = bench / "sites"
    try:
        for p in sorted(sites.iterdir()):
            if p.is_dir() and (p / "site_config.json").is_file():
                return p.name
    except OSError:
        pass
    return "<site>"


def asset_path(bench: Path, url: str) -> Path | None:
    """Map a Frappe /assets URL to the file the web server would serve."""
    clean = url.split("#", 1)[0].split("?", 1)[0].strip()
    if clean.startswith("/assets/"):
        rel = clean[len("/assets/"):]
    elif clean.startswith("assets/"):
        rel = clean[len("assets/"):]
    else:
        return None
    # NOTE: sites/assets/<app> is usually a *symlink* into apps/<app>/<app>/public.
    # Using Path.resolve() here would follow it and make relative_to(root) fail,
    # so normalise lexically instead and let is_file() follow the link later.
    root = bench / "sites" / "assets"
    path = Path(os.path.normpath(str(root / rel)))
    try:
        path.relative_to(root)  # refuse ../ traversal
    except ValueError:
        return None
    return path


def load_index(path: Path, report: Report) -> dict[str, str]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        report.add("FAIL", "index-unreadable", f"cannot read {path}: {exc}")
        return {}
    entries: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, str) and (value.startswith("/assets/") or value.startswith("assets/")):
            entries[key] = value
        else:
            report.add(
                "WARN",
                "index-entry-shape",
                f"{path.name}: {key} -> {value!r} is not a local /assets path (skipped)",
            )
    return entries


def check_index(bench: Path, index_file: Path, report: Report) -> dict[str, str]:
    entries = load_index(index_file, report)
    for key, url in sorted(entries.items()):
        path = asset_path(bench, url)
        if path is None:
            report.add("WARN", "external-asset", f"{key}: {url} is not a local /assets path")
            continue
        if not path.is_file():
            report.add(
                "FAIL",
                "missing-bundle",
                f"{index_file.name}: {key} -> {url} is missing on disk",
                path=str(path),
            )
        elif path.stat().st_size == 0:
            report.add("FAIL", "empty-bundle", f"{index_file.name}: {key} -> {url} is empty", path=str(path))
        else:
            report.passed()
    return entries


def check_stale_hashes(bench: Path, entries: dict[str, str], report: Report) -> None:
    """Diagnose an index that names a hash the build no longer produced."""
    for key, url in sorted(entries.items()):
        path = asset_path(bench, url)
        if path is None:
            continue
        directory = path.parent
        if not directory.is_dir():
            continue
        stem = key.rsplit(".", 1)[0]
        ext = key.rsplit(".", 1)[-1]
        pattern = glob.escape(stem) + ".*." + ext
        matches = sorted(p.name for p in directory.glob(pattern) if p.is_file())
        if not path.is_file() and matches:
            for finding in report.findings:
                if finding["code"] == "missing-bundle" and finding.get("path") == str(path):
                    finding["message"] += f" (disk instead has: {', '.join(matches[:4])})"
                    finding["code"] = "missing-bundle-stale-hash"
        elif len(matches) > 1:
            report.add(
                "WARN",
                "duplicate-hash",
                f"{key}: {len(matches)} hashed builds in {directory.name}: {', '.join(matches[:3])} ...",
            )


def check_index_freshness(
    bench: Path, index_files: list[Path], entries: dict[str, str], skew: int, report: Report
) -> None:
    """A build that re-hashed bundles without rewriting the index leaves the
    index *older* than the bundles. That is the exact 02:03 / 15:35 failure."""
    mtimes = [f.stat().st_mtime for f in index_files if f.is_file()]
    if not mtimes:
        return
    index_mtime = max(mtimes)
    directories: set[Path] = set()
    for url in entries.values():
        path = asset_path(bench, url)
        if path is not None:
            directories.add(path.parent)
    for directory in sorted(directories):
        if not directory.is_dir():
            continue
        newest, newest_name = 0.0, ""
        for f in directory.iterdir():
            if f.is_file() and not f.name.endswith(".map") and HASHED_FILE.search(f.name):
                m = f.stat().st_mtime
                if m > newest:
                    newest, newest_name = m, f.name
        if newest and newest - index_mtime > skew:
            report.add(
                "FAIL",
                "stale-index",
                f"assets.json is {int(newest - index_mtime)}s OLDER than {directory.name}/{newest_name} "
                "— a build re-hashed bundles without rewriting the index",
                hint="rebuild with build_and_verify.sh; do not switch the candidate symlink",
            )
        else:
            report.passed()


def check_spa_shell(bench: Path, report: Report) -> list[str]:
    """The SPA shell is NOT in assets.json, so a stale shell whitescreens even
    when every bundle is fine. Check every /assets reference it makes."""
    app = bench / "apps" / "suite" / "suite"
    shell = app / "www" / "suite.html"
    built = app / "public" / "frontend" / "index.html"
    if not shell.is_file():
        alt = bench / "apps" / "suite" / "www" / "suite.html"
        shell = alt if alt.is_file() else shell
    if not shell.is_file():
        report.add("WARN", "no-suite-shell", "suite www/suite.html not found; SPA reference check skipped")
        return []

    try:
        text = shell.read_text(encoding="utf-8")
    except OSError as exc:
        report.add("FAIL", "shell-unreadable", f"cannot read {shell}: {exc}")
        return []
    refs = sorted(set(ASSET_REF.findall(text)))
    for ref in refs:
        path = asset_path(bench, ref)
        if path is None:
            report.add("WARN", "external-shell-ref", f"suite.html references non-local {ref}")
            continue
        if not path.is_file():
            report.add(
                "FAIL",
                "missing-shell-ref",
                f"suite.html references {ref} which is missing on disk",
                path=str(path),
            )
        elif path.stat().st_size == 0:
            report.add("FAIL", "empty-shell-ref", f"suite.html references empty {ref}", path=str(path))
        else:
            report.passed()

    mains = [r for r in refs if MAIN_ENTRY.search(r)]
    if not mains:
        report.add("FAIL", "no-main-entry", "suite.html has no index-*.js entry script")
    if built.is_file():
        if _sha256(shell) != _sha256(built):
            report.add(
                "FAIL",
                "shell-out-of-sync",
                f"{shell.name} differs from the built {built.name} — the SPA shell is stale",
                hint=f"cp {built} {shell}",
            )
        else:
            report.passed()
    else:
        report.add("WARN", "no-built-index", f"{built} not found; cannot compare the SPA shell")

    assets_dir = app / "public" / "frontend" / "assets"
    if assets_dir.is_dir():
        entries = sorted(p.name for p in assets_dir.glob("index-*.js") if p.is_file())
        if len(entries) > 1:
            report.add(
                "WARN",
                "multiple-spa-builds",
                f"{len(entries)} index-*.js builds present: {', '.join(entries[:3])} ... "
                "(harmless as long as suite.html points at one that exists)",
            )
    return [r for r in refs if r.startswith("/assets/")]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def head_status(url: str, timeout: float, retries: int = 2) -> tuple[int, str]:
    """One HEAD probe, with a short retry so a single reset is not a false FAIL."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return _head_once(url, timeout)
        except OSError as exc:
            last = exc
            if attempt < retries:
                time.sleep(0.1 * (attempt + 1))
    raise last  # type: ignore[misc]


def _head_once(url: str, timeout: float) -> tuple[int, str]:
    parsed = urlparse(url)
    cls = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
    conn = cls(parsed.netloc, timeout=timeout)
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    headers = {"User-Agent": "verify_assets/1.0"}
    try:
        conn.request("HEAD", path, headers=headers)
        resp = conn.getresponse()
        status, ctype = resp.status, resp.getheader("content-type") or ""
        resp.read()
        if status in (405, 501):  # some static handlers dislike HEAD
            conn.request("GET", path, headers={**headers, "Range": "bytes=0-0"})
            resp = conn.getresponse()
            status, ctype = resp.status, resp.getheader("content-type") or ""
            resp.close()
        return status, ctype
    finally:
        conn.close()


def check_http(
    base: str, urls: list[str], workers: int, timeout: float, retries: int, report: Report
) -> None:
    targets = sorted({base.rstrip("/") + u for u in urls if u.startswith("/assets/")})
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(head_status, u, timeout, retries): u for u in targets}
        for future, url in futures.items():
            try:
                status, ctype = future.result()
            except Exception as exc:  # noqa: BLE001 - report every unreachable asset
                report.add("FAIL", "http-error", f"{url}: {type(exc).__name__}: {exc}")
                continue
            if status != 200:
                report.add("FAIL", "http-status", f"{url} returned HTTP {status}")
            elif ctype.startswith("text/html"):
                report.add("FAIL", "html-instead-of-asset", f"{url} returned text/html (bad asset route)")
            else:
                report.passed()


def prune_orphan_entries(bench: Path, index_files: list[Path]) -> list[dict]:
    """Drop index keys whose bundle source no longer exists and whose hashed
    file is gone entirely.

    Frappe's esbuild ``write_assets_json`` only ever merges keys
    (``Object.assign({}, old, new)``) and never removes them. A bundle removed
    by an app upgrade therefore leaves a permanent 404 entry in assets.json.
    Such a key can never be loaded (the file is gone), so removing it is safe;
    a timestamped backup is always written first.

    A *real* stale hash (index names hash A, disk still has hash B for the same
    bundle) is deliberately NOT pruned — that one needs a rebuild.
    """
    removed: list[dict] = []
    stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    for index_file in index_files:
        if not index_file.is_file():
            continue
        try:
            data = json.loads(index_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        orphans: list[str] = []
        for key, value in list(data.items()):
            if not isinstance(value, str):
                continue
            path = asset_path(bench, value)
            if path is None or path.is_file():
                continue
            stem, _, ext = key.rpartition(".")
            pattern = glob.escape(stem) + ".*." + ext
            if path.parent.is_dir() and any(path.parent.glob(pattern)):
                continue  # stale hash, not an orphan -> rebuild instead
            orphans.append(key)
        if not orphans:
            continue
        backup = index_file.with_name(f"{index_file.name}.bak-{stamp}")
        shutil.copy2(index_file, backup)
        for key in orphans:
            data.pop(key, None)
        index_file.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
        removed.append({"index": index_file.name, "keys": orphans, "backup": str(backup)})
    return removed


def repair_commands(bench: Path, site: str) -> list[str]:
    frappe_app = bench / "apps" / "frappe"
    suite_app = bench / "apps" / "suite" / "suite"
    verifier = Path(__file__).resolve().parent / "verify_assets.py"
    return [
        f"cd {bench}",
        f"(cd {frappe_app} && node esbuild --production --apps frappe,erpnext,reli_lims)  "
        "# esbuild only: pilot build triggers vite, which fails in the container",
        f"(cd {frappe_app} && node esbuild --production --apps suite)  "
        "# ff_integration.bundle.js is ESM and must be bundled",
        f"python3 {verifier} --bench {bench} --prune   "
        "# drop orphan keys whose bundles no longer exist (backup written)",
        f"cp {suite_app}/public/frontend/index.html {suite_app}/www/suite.html   "
        "# only when the SPA shell is stale",
        f"# clear Frappe's asset cache for site {site} (bench --site {site} clear-cache, or frappe.clear_cache())",
        f"python3 {verifier} --bench {bench} --strict",
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Frappe asset index / SPA shell integrity")
    ap.add_argument("--bench", help="bench path (default: FRAPPE_BENCH or auto-detect from cwd)")
    ap.add_argument("--site", help="site name, used only in the printed repair commands")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict", action="store_true", help="treat WARN as failure")
    ap.add_argument("--prune", action="store_true",
                    help="remove orphan index keys (bundle source gone, no hashed file at all); "
                         "writes a timestamped backup first, then runs the checks")
    ap.add_argument("--url", help="also GET/HEAD every asset through this base URL, e.g. http://carl:8000")
    ap.add_argument("--http-workers", type=int, default=16)
    ap.add_argument("--http-timeout", type=float, default=5.0)
    ap.add_argument("--http-retries", type=int, default=2,
                    help="retries per URL for transient connection resets (default 2)")
    ap.add_argument("--skew-seconds", type=int, default=120,
                    help="max allowed age gap between assets.json and its bundles (default 120s)")
    ap.add_argument("--max-print", type=int, default=40)
    args = ap.parse_args()

    started = time.monotonic()
    bench = detect_bench(args.bench)
    site = args.site or guess_site(bench)
    report = Report()
    assets_dir = bench / "sites" / "assets"
    index_files = [assets_dir / name for name in ("assets.json", "assets-rtl.json")]
    pruned = prune_orphan_entries(bench, index_files) if args.prune else []
    if pruned and not args.json:
        for item in pruned:
            print(f"  prune: {item['index']} removed {len(item['keys'])} orphan key(s): "
                  f"{', '.join(item['keys'])}")
            print(f"         backup: {item['backup']}")

    all_entries: dict[str, str] = {}
    for index_file in index_files:
        if not index_file.is_file():
            report.add("WARN", "index-missing", f"{index_file.name} not found")
            continue
        all_entries.update(check_index(bench, index_file, report))
    check_stale_hashes(bench, all_entries, report)
    check_index_freshness(bench, index_files, all_entries, args.skew_seconds, report)
    shell_refs = check_spa_shell(bench, report)

    if args.url:
        check_http(args.url, list(all_entries.values()) + shell_refs,
                   args.http_workers, args.http_timeout, args.http_retries, report)

    fails, warns = report.count("FAIL"), report.count("WARN")
    broken = fails > 0 or (args.strict and warns > 0)
    elapsed = time.monotonic() - started

    if args.json:
        print(json.dumps({
            "bench": str(bench), "site": site, "ok": not broken,
            "checks_ok": report.ok, "fail": fails, "warn": warns,
            "index_entries": len(all_entries), "shell_refs": len(shell_refs),
            "http_checked": bool(args.url), "elapsed_s": round(elapsed, 2),
            "findings": report.findings, "pruned": pruned,
            "repair": repair_commands(bench, site) if broken else [],
        }, ensure_ascii=False, indent=2))
        return 1 if broken else 0

    print(f"verify_assets: bench={bench}  site={site}")
    print(f"  index entries : {len(all_entries)}  (assets.json + assets-rtl.json)")
    print(f"  SPA refs      : {len(shell_refs)}  (suite.html)")
    print(f"  HTTP checks   : {'yes -> ' + args.url if args.url else 'no (pass --url to enable)'}")
    print(f"  OK {report.ok}   WARN {warns}   FAIL {fails}   ({elapsed:.2f}s)")
    for f in report.findings[: args.max_print]:
        print(f"  [{f['level']}] {f['code']}: {f['message']}")
        if f.get("hint"):
            print(f"          hint: {f['hint']}")
    if len(report.findings) > args.max_print:
        print(f"  ... {len(report.findings) - args.max_print} more (use --json for the full list)")
    if broken:
        print("\n  RESULT: FAIL — do NOT switch the candidate symlink / do not call the deploy done.")
        print("  Repair (in order, then re-run this script with --strict):")
        for i, cmd in enumerate(repair_commands(bench, site), 1):
            print(f"   {i}. {cmd}")
    else:
        print(f"\n  RESULT: PASS{'' if not warns else f' ({warns} warning(s), non-strict)'}")
    return 1 if broken else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"verify_assets: internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
