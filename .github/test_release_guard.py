"""Synthetic release-policy regressions; no GitHub credentials or live writes."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from shutil import which

spec = importlib.util.spec_from_file_location(
    "release_guard", Path(__file__).with_name("release_guard.py")
)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
SHA = "a" * 40
POLICY = {
    "trigger": "workflow_run",
    "validation_workflow": ".github/workflows/validate.yml",
}


def event(**changes):
    run = {
        "conclusion": "success",
        "event": "push",
        "head_branch": "main",
        "head_sha": SHA,
        "path": POLICY["validation_workflow"],
        "head_repository": {"full_name": "example/integration"},
    }
    run.update(changes)
    return {"workflow_run": run}


class QualificationTests(unittest.TestCase):
    def test_exact_default_push_qualifies(self):
        guard.validate_event(
            "workflow_run", event(), "example/integration", "main", SHA, POLICY
        )

    def test_untrusted_or_failed_validation_rejected(self):
        for change in (
            {"conclusion": "failure"},
            {"conclusion": "skipped"},
            {"event": "pull_request"},
            {"event": "workflow_dispatch"},
            {"head_branch": "feature"},
            {"head_sha": "b" * 40},
            {"path": ".github/workflows/other.yml"},
            {"head_repository": {"full_name": "fork/repo"}},
        ):
            with self.subTest(change=change), self.assertRaises(guard.Rejected):
                guard.validate_event(
                    "workflow_run",
                    event(**change),
                    "example/integration",
                    "main",
                    SHA,
                    POLICY,
                )

    def test_manual_bypass_rejected(self):
        with self.assertRaises(guard.Rejected):
            guard.validate_event(
                "workflow_dispatch", {}, "example/integration", "main", SHA, POLICY
            )

    def test_release_branch_requires_exact_push(self):
        policy = {"trigger": "release_branch"}
        source = {
            "repository": {"full_name": "example/integration"},
            "after": SHA,
            "ref": "refs/heads/release/v1.2.3",
            "deleted": False,
        }
        guard.validate_event("push", source, "example/integration", "main", SHA, policy)
        for change in (
            {"ref": "refs/heads/main"},
            {"deleted": True},
            {"after": "b" * 40},
        ):
            with self.subTest(change=change), self.assertRaises(guard.Rejected):
                guard.validate_event(
                    "push",
                    dict(source, **change),
                    "example/integration",
                    "main",
                    SHA,
                    policy,
                )

    def test_changed_main_rejected_even_for_existing_version(self):
        with self.assertRaises(guard.Rejected):
            guard.decision("1.2.3", SHA, "b" * 40, {}, SHA, True, [])

    def test_existing_version_skips_only_identical_installable_content(self):
        self.assertFalse(guard.decision("1.2.3", SHA, SHA, {}, "b" * 40, True, []))
        for tag, identical in ((None, True), ("b" * 40, False)):
            with self.assertRaises(guard.Rejected):
                guard.decision("1.2.3", SHA, SHA, {}, tag, identical, [])

    def test_orphan_or_prerelease_tag_is_never_reused(self):
        with self.assertRaises(guard.Rejected):
            guard.decision("1.2.3", SHA, SHA, None, SHA, True, [])
        with self.assertRaises(guard.Rejected):
            guard.decision("1.2.3", SHA, SHA, {"prerelease": True}, SHA, True, [])

    def test_numeric_version_order_and_manifest_v_prefix(self):
        self.assertTrue(
            guard.decision("2026.12.10", SHA, SHA, None, None, False, ["v2026.12.9"])
        )
        self.assertEqual(guard.version_tuple("v0.9.33"), (0, 9, 33))
        for version in ("1.2.3", "1.2.2"):
            with self.assertRaises(guard.Rejected):
                guard.decision(version, SHA, SHA, None, None, False, ["v1.2.3"])

    def test_fingerprint_detects_runtime_change_but_ignores_docs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                return subprocess.check_output(  # noqa: S603 - synthetic fixed Git commands, no shell
                    [which("git"), "-C", directory, *args], text=True
                ).strip()

            git("init", "-q")
            git("config", "user.name", "Synthetic")
            git("config", "user.email", "test@example.invalid")
            (root / "component").mkdir()
            (root / "component/manifest.json").write_text('{"version":"1.0.0"}')
            (root / "hacs.json").write_text("{}")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            (root / "README.md").write_text("documentation")
            git("add", ".")
            git("commit", "-qm", "docs")
            docs = git("rev-parse", "HEAD")
            import os

            previous = os.getcwd()
            try:
                os.chdir(directory)
                self.assertEqual(
                    guard.fingerprint(base, ["component", "hacs.json"]),
                    guard.fingerprint(docs, ["component", "hacs.json"]),
                )
                (root / "component/code.py").write_text("CHANGED = True\n")
                git("add", ".")
                git("commit", "-qm", "runtime")
                changed = git("rev-parse", "HEAD")
                self.assertNotEqual(
                    guard.fingerprint(base, ["component", "hacs.json"]),
                    guard.fingerprint(changed, ["component", "hacs.json"]),
                )
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
