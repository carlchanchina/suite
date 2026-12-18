# Copyright (c) 2026, Wekona and contributors
# For license information, please see license.txt
"""Every ``__()`` string shipped by the Drive / Sheets / Writer SPAs must have a Chinese translation.

Those apps translate at runtime: ``__('Create')`` looks the English msgid up in
``window.translatedMessages``, which ``suite.drive.api.product.get_translations`` fills from the app's
zh catalogs (``suite/translations/zh.csv`` plus the compiled ``suite/locale/zh.po`` and
``suite/drive/locale/zh.po``). A wrapped msgid that is missing from all three renders as English on a
zh site, and a translation that drops a ``{0}`` placeholder prints the raw token. This test keeps the
catalog in step with the source without needing a bench, node_modules or gettext compilation.
"""

import csv
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPS = ("drive", "sheets", "writer")
CATALOG_FILES = (
    ROOT / "suite/locale/zh.po",
    ROOT / "suite/drive/locale/zh.po",
    ROOT / "suite/translations/zh.csv",
)
I18N_PATCHES = ROOT / "frontend/i18n-patches.json"

CALL_RE = re.compile(r"""__\(\s*(['"`])((?:\\.|(?!\1).)*)\1""", re.S)
PLACEHOLDER_RE = re.compile(r"\{[A-Za-z0-9_]+\}")


def po_unescape(value: str) -> str:
    out = []
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            nxt = value[index + 1]
            out.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def parse_po(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
        msgid: list[str] = []
        msgstr: list[str] = []
        state = None
        for line in block.splitlines():
            if line.startswith("msgid "):
                state = "id"
                msgid = [line[6:].strip()]
            elif line.startswith("msgstr "):
                state = "str"
                msgstr = [line[7:].strip()]
            elif line.startswith('"') and state:
                (msgid if state == "id" else msgstr).append(line.strip())
            else:
                state = None
        if not msgid:
            continue
        key = po_unescape("".join(part[1:-1] for part in msgid))
        value = po_unescape("".join(part[1:-1] for part in msgstr)) if msgstr else ""
        if key:
            entries[key] = value
    return entries


def parse_csv(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.reader(handle):
            if not row:
                continue
            entries[row[0]] = row[1] if len(row) > 1 else ""
    return entries


def merged_catalog() -> dict[str, str]:
    catalog: dict[str, str] = {}
    for path in CATALOG_FILES:
        entries = parse_csv(path) if path.suffix == ".csv" else parse_po(path)
        for key, value in entries.items():
            if value.strip() and (key not in catalog or not catalog[key].strip()):
                catalog[key] = value
    return catalog


def js_unescape(literal: str) -> str:
    return literal.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def _collect_literals(source: str, origin: str, literals: dict[str, set[str]]) -> None:
    for match in CALL_RE.finditer(source):
        literal = js_unescape(match.group(2))
        if not literal.strip():
            continue
        literals.setdefault(literal, set()).add(origin)


def wrapped_literals() -> dict[str, set[str]]:
    literals: dict[str, set[str]] = {}
    for app in APPS:
        for path in sorted((ROOT / "frontend/src/apps" / app).rglob("*")):
            if path.suffix not in (".vue", ".js", ".ts"):
                continue
            source = path.read_text(encoding="utf-8")
            _collect_literals(source, str(path.relative_to(ROOT)), literals)
    if I18N_PATCHES.is_file():
        manifest = json.loads(I18N_PATCHES.read_text(encoding="utf-8"))
        for rel, replacements in manifest.get("files", {}).items():
            for replacement in replacements:
                _collect_literals(
                    replacement.get("new", ""),
                    f"{I18N_PATCHES.relative_to(ROOT)}#{rel}",
                    literals,
                )
    return literals


class I18nSourcePatchManifest(unittest.TestCase):
    def test_manifest_exists_and_uses_expected_shape(self):
        self.assertTrue(I18N_PATCHES.is_file(), "frontend/i18n-patches.json is missing")
        manifest = json.loads(I18N_PATCHES.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("version"), 1)
        self.assertIsInstance(manifest.get("files"), dict)
        self.assertTrue(manifest["files"])

    def test_every_patch_applies_exactly_once(self):
        manifest = json.loads(I18N_PATCHES.read_text(encoding="utf-8"))
        for rel, replacements in manifest["files"].items():
            path = ROOT / rel
            self.assertTrue(path.is_file(), f"manifest target missing: {rel}")
            source = path.read_text(encoding="utf-8")
            for index, replacement in enumerate(replacements):
                old = replacement["old"]
                self.assertTrue(old, f"{rel} #{index}: empty old text")
                count = source.count(old)
                self.assertEqual(
                    count,
                    1,
                    f"{rel} #{index}: expected one match, found {count} — update i18n-patches.json",
                )
                source = source.replace(old, replacement["new"], 1)


class ChineseCatalogCoversWrappedStrings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = merged_catalog()
        cls.literals = wrapped_literals()

    def test_catalogs_are_found(self):
        self.assertGreater(len(self.catalog), 1000)
        self.assertGreater(len(self.literals), 500)

    def test_every_wrapped_literal_has_a_translation(self):
        missing = sorted(
            literal
            for literal in self.literals
            if not self.catalog.get(literal, "").strip()
        )
        detail = "\n".join(f"  {literal!r} <- {sorted(self.literals[literal])}" for literal in missing)
        self.assertFalse(missing, f"missing zh translations:\n{detail}")

    def test_translations_keep_placeholders(self):
        mismatched = []
        for literal in sorted(self.literals):
            translated = self.catalog.get(literal, "")
            if not translated:
                continue
            expected = set(PLACEHOLDER_RE.findall(literal))
            actual = set(PLACEHOLDER_RE.findall(translated))
            if expected != actual:
                mismatched.append((literal, translated))
        self.assertFalse(mismatched, f"placeholder mismatch:\n{mismatched}")

    def test_csv_rows_are_well_formed(self):
        path = ROOT / "suite/translations/zh.csv"
        seen: set[str] = set()
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for lineno, row in enumerate(csv.reader(handle), start=1):
                if not row:
                    continue
                self.assertEqual(len(row), 2, f"line {lineno} must have exactly msgid,msgstr")
                self.assertTrue(row[0].strip(), f"line {lineno} has an empty msgid")
                self.assertTrue(row[1].strip(), f"line {lineno} has an empty translation")
                self.assertNotIn(row[0], seen, f"line {lineno} repeats msgid {row[0]!r}")
                seen.add(row[0])


if __name__ == "__main__":
    unittest.main()
