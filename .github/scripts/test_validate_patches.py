"""Unit tests for the stdlib PATCHES.yaml gate."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

import validate_patches as vp


def manifest_text(base_commit: str, files: list[str], *, patch_id: str = "demo-patch") -> str:
    listed = "\n".join(f"      - {path}" for path in files)
    return (
        "upstream: frappe/suite\n"
        f"base_tag: {base_commit[:10]}\n"
        f"base_commit: {base_commit}\n"
        f"merge_base: {base_commit}\n"
        "release: wekona/v0.1.0\n"
        "patches:\n"
        f"  - id: {patch_id}\n"
        f"    commits: {base_commit}..HEAD\n"
        "    files:\n"
        f"{listed}\n"
        '    why: "unit test"\n'
        "    regression_tests:\n"
        "      - suite/tests/test_zh_translations.py\n"
        "    upstream_pr: null\n"
        '    remove_when: "never"\n'
    )


class TestManifestParser(unittest.TestCase):
    def test_parses_current_shape(self):
        data = vp.parse_manifest(
            "upstream: frappe/suite\n"
            "base_tag: 624a166558\n"
            "base_commit: 624a1665581051ca487a6c37f7e5d51b3ee67d05\n"
            "merge_base: 624a1665581051ca487a6c37f7e5d51b3ee67d05\n"
            "release: wekona/suite-baseline-20261205\n"
            "patches:\n"
            "  - id: suite-demo\n"
            "    commits: 624a166558..wekona/suite-baseline-20261205\n"
            "    files:\n"
            "      - suite/hooks.py\n"
            "    why: \"demo\"\n"
            "    regression_tests:\n"
            "      - suite/tests/test_zh_translations.py\n"
            "    upstream_pr: null\n"
            "    remove_when: \"later\"\n"
        )
        self.assertEqual(data["base_tag"], "624a166558")
        self.assertEqual(data["patches"][0]["files"], ["suite/hooks.py"])
        self.assertIsNone(data["patches"][0]["upstream_pr"])

    def test_rejects_unexpected_indentation(self):
        with self.assertRaises(vp.ManifestError):
            vp.parse_manifest("base_commit: x\n    bad: y\n")


class TestManifestValidation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        (self.root / "suite/tests").mkdir(parents=True)
        (self.root / "suite/tests/test_zh_translations.py").write_text("pass\n")
        (self.root / "existing.py").write_text("base\n")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        (self.root / "existing.py").write_text("changed\n")
        (self.root / "new.py").write_text("new\n")
        self.git("add", ".")
        self.git("commit", "-m", "change")
        # Recreate the worktree after commit (diff base_commit..HEAD).
        self.diff = {"existing.py", "new.py"}

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True
        )
        return result.stdout

    def validate(self, data: dict):
        return vp.validate_manifest(data, self.root, diff_files=self.diff, check_diff=True)

    def valid_data(self, files=None):
        return vp.parse_manifest(
            manifest_text(self.base, files if files is not None else ["existing.py", "new.py"])
        )

    def test_valid_manifest_passes(self):
        self.assertEqual(self.validate(self.valid_data()), [])

    def test_unregistered_changed_file_fails(self):
        errors = self.validate(self.valid_data(files=["existing.py"]))
        self.assertTrue(any("not registered" in error for error in errors))
        self.assertTrue(any("new.py" in error for error in errors))

    def test_stale_listed_file_fails(self):
        errors = self.validate(self.valid_data(files=["existing.py", "new.py", "stale.py"]))
        self.assertTrue(any("does not exist" in error for error in errors))

        (self.root / "stale.py").write_text("exists\n")
        errors = self.validate(self.valid_data(files=["existing.py", "new.py", "stale.py"]))
        self.assertTrue(any("unchanged since base_commit" in error for error in errors))

    def test_duplicate_file_ownership_fails(self):
        text = manifest_text(self.base, ["existing.py", "new.py"])
        second = (
            "  - id: second-patch\n"
            f"    commits: {self.base}..HEAD\n"
            "    files:\n"
            "      - existing.py\n"
            '    why: "duplicate"\n'
            "    regression_tests:\n"
            "      - suite/tests/test_zh_translations.py\n"
            "    upstream_pr: null\n"
            '    remove_when: "never"\n'
        )
        data = vp.parse_manifest(text + second)
        errors = self.validate(data)
        self.assertTrue(any("already owned" in error for error in errors))

    def test_duplicate_id_fails(self):
        data = self.valid_data()
        data["patches"].append(dict(data["patches"][0], files=["missing.py"]))
        errors = vp.validate_manifest(data, self.root, check_diff=False)
        self.assertTrue(any("duplicate id" in error for error in errors))

    def test_missing_regression_test_and_file_fail(self):
        data = self.valid_data()
        data["patches"][0]["regression_tests"] = ["suite/tests/missing.py"]
        errors = vp.validate_manifest(data, self.root, check_diff=False)
        self.assertTrue(any("regression test does not exist" in error for error in errors))

    def test_malformed_base_commit_fails(self):
        data = self.valid_data()
        data["base_commit"] = "not-a-sha"
        errors = vp.validate_manifest(data, self.root, check_diff=False)
        self.assertTrue(any("40-char" in error for error in errors))


if __name__ == "__main__":
    unittest.main()