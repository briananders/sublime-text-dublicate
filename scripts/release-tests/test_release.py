"""Exercise release policies in disposable Git repositories, without publishing."""
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]


def load(name):
    """Load scripts with hyphenated names without invoking their command entrypoint."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VersionTests(unittest.TestCase):
    """Check deterministic versions, synchronized metadata and actual Git hooks."""

    def setUp(self):
        """Create a fresh repository containing each supported metadata format."""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.version = load("version")
        self.version.ROOT = self.root
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Release Test")
        self.git("config", "user.email", "release@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        (self.root / "seed").write_text("seed")
        self.commit("anchor")
        self.config = {"base": "3.2.9", "anchor": self.git("rev-parse", "HEAD"), "json": ["package.json", "package-lock.json", "release.json", "manifest.json"], "plists": ["Info.plist"]}
        (self.root / ".release.json").write_text(json.dumps(self.config))
        for name in self.config["json"]:
            (self.root / name).write_text(json.dumps({"version": "3.2.9", "name": "fixture", "packages": {"": {"version": "3.2.9"}}, "kept": "yes"}))
        (self.root / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "3.2.9", "CFBundleVersion": "1", "kept": "yes"}))
        (self.root / "VERSION").write_text("3.2.9\n")

    def git(self, *args):
        """Run Git only in the temporary fixture."""
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True, stderr=subprocess.PIPE).strip()

    def commit(self, message):
        """Create a real commit to test history rather than mocking its count."""
        self.git("add", ".")
        self.git("commit", "-m", message)

    def test_pending_and_committed_versions_match(self):
        """One commit increments exactly one patch and reruns stay deterministic."""
        self.assertEqual(self.version.release_version(self.config), ("3.2.9", 1))
        expected = self.version.release_version(self.config, True)
        self.commit("next")
        self.assertEqual(self.version.release_version(self.config), expected)
        self.assertEqual(expected[0], "3.2.10")

    def test_all_metadata_is_synchronized(self):
        """Keep lockfile roots, manifests and plist build identity consistent."""
        self.version.stamp(self.config, "3.2.10", 12)
        for name in self.config["json"]:
            value = json.loads((self.root / name).read_text())
            self.assertEqual(value["version"], "3.2.10")
            self.assertEqual(value["kept"], "yes")
            self.assertEqual(value["packages"][""]["version"], "3.2.10")
        self.assertEqual(json.loads((self.root / "release.json").read_text())["build"], "12")
        plist = plistlib.loads((self.root / "Info.plist").read_bytes())
        self.assertEqual(plist["CFBundleShortVersionString"], "3.2.10")
        self.assertEqual(plist["CFBundleVersion"], "12")
        self.assertEqual((self.root / "VERSION").read_text(), "3.2.10\n")

    def test_merge_increments_once(self):
        """A merged feature history counts as one integration commit on main."""
        self.commit("metadata")
        self.git("checkout", "-b", "feature")
        for index in range(2):
            (self.root / f"feature-{index}").write_text("feature")
            self.commit("feature")
        self.git("checkout", "main")
        self.git("merge", "--no-ff", "feature", "-m", "merge")
        self.assertEqual(self.version.release_version(self.config)[0], "3.2.11")

    def test_unrelated_anchor_fails(self):
        """Missing history must not silently restart the release sequence."""
        self.config["anchor"] = "0" * 40
        with self.assertRaises(subprocess.CalledProcessError):
            self.version.release_version(self.config)

    def test_shallow_clone_fails(self):
        """Shallow checkouts cannot produce trusted version counts."""
        self.commit("metadata")
        clone = self.root / "clone"
        subprocess.run(["git", "clone", "--depth=1", self.root.as_uri(), str(clone)], check=True, capture_output=True)
        self.version.ROOT = clone
        with self.assertRaisesRegex(ValueError, "Full history"):
            self.version.release_version(self.config)

    def test_component_limit(self):
        """Reject versions Chrome cannot accept before uploading any artifact."""
        self.config["base"] = "1.0.65535"
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.version.release_version(self.config, True)

    def test_custom_hook_configuration_is_preserved(self):
        """Installation cannot replace a user's existing hook manager."""
        self.git("config", "core.hooksPath", "custom-hooks")
        with self.assertRaisesRegex(ValueError, "Existing hooksPath"):
            self.version.install()
        self.assertEqual(self.git("config", "--get", "core.hooksPath"), "custom-hooks")

    def test_existing_hook_is_preserved(self):
        """A conventional hook must not be disabled by installation."""
        (self.root / ".git/hooks/pre-commit").write_text("existing")
        with self.assertRaisesRegex(ValueError, "Existing pre-commit"):
            self.version.install()

    def test_real_hook_stages_only_metadata(self):
        """A developer's actual commit receives the predicted version."""
        (self.root / "scripts").mkdir()
        shutil.copy(SCRIPTS / "version.py", self.root / "scripts/version.py")
        (self.root / ".githooks").mkdir()
        hook = self.root / ".githooks/pre-commit"
        hook.write_text((SCRIPTS.parent / ".githooks/pre-commit").read_text())
        shutil.copy(SCRIPTS / "check-source.py", self.root / "scripts/check-source.py")
        for document in ["README.md", "MEMORY.md", "AGENTS.md", "DEPLOYMENT.md"]:
            (self.root / document).write_text("Test fixture contract\n")
        hook.chmod(0o755)
        self.version.install()
        self.version.install()
        expected, _ = self.version.release_version(self.config, True)
        self.commit("hooked")
        self.assertEqual(self.git("show", "HEAD:VERSION"), expected)
        self.assertEqual(self.version.release_version(self.config)[0], expected)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_unstaged_metadata_fails_before_staging(self):
        """The hook must not add unrelated unreviewed manifest edits."""
        self.commit("metadata")
        (self.root / "package.json").write_text('{"name":"unreviewed"}')
        with patch("sys.argv", ["version.py", "--pending", "--stage"]):
            with self.assertRaisesRegex(ValueError, "Stage or stash"):
                self.version.main()
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_invalid_base_is_rejected(self):
        """Reject malformed versions instead of writing invalid package manifests."""
        for version in ["1.0", "01.0.0", "-1.0.0", "1.0.0-beta"]:
            with self.subTest(version=version):
                self.config["base"] = version
                with self.assertRaisesRegex(ValueError, "Base version"):
                    self.version.release_version(self.config)

    def test_missing_plist_key_fails(self):
        """Broken bundle metadata cannot result in a seemingly valid release."""
        (self.root / "Info.plist").write_bytes(plistlib.dumps({"other": "value"}))
        with self.assertRaisesRegex(ValueError, "Expected exactly one"):
            self.version.stamp(self.config, "3.2.10", 2)
        self.assertEqual((self.root / "VERSION").read_text(), "3.2.9\n")


class ReleaseTests(unittest.TestCase):
    """Check batching, replay, retry checkpoints and unsafe history guards."""

    def setUp(self):
        """Load the orchestration code with no publishing side effects."""
        self.release = load("release")

    def test_first_push_releases_only_tip(self):
        """A branch-creation event alone must not replay historical projects."""
        self.assertEqual(self.release.commits("0" * 40, "tip"), ["tip"])

    def test_batch_is_ordered(self):
        """Chronological first-parent order determines release order."""
        with patch.object(self.release, "run", side_effect=["", "first\nsecond"]) as run:
            self.assertEqual(self.release.commits("base", "tip"), ["first", "second"])
            self.assertIn("--reverse", run.call_args.args)
            self.assertIn("--first-parent", run.call_args.args)

    def test_rewritten_history_fails(self):
        """A force-push cannot reuse earlier patch numbers."""
        with patch.object(self.release, "run", side_effect=subprocess.CalledProcessError(1, "git")):
            with self.assertRaises(subprocess.CalledProcessError):
                self.release.commits("before", "after")


class NpmTests(unittest.TestCase):
    """Check duplicate retries and the distinction between absence and network failure."""

    @unittest.skipUnless((SCRIPTS / "publish-npm.py").exists(), "not an npm destination")
    def test_registry_paths(self):
        """Publish only missing versions; fail closed on outages or authorization errors."""
        module = load("publish-npm")
        package = json.dumps({"name": "fixture", "version": "1.0.1"})
        scenarios = [(0, '{"version":"1.0.1","gitHead":"source"}', "", False, False), (0, '[{"version":"1.0.1","gitHead":"source"}]', "", False, False), (1, '{"error":{"code":"E404"}}', "", True, False), (1, "", '{"error":{"code":"E401"}}', False, True), (1, "", "offline", False, True)]
        for code, stdout, stderr, publish, fails in scenarios:
            with self.subTest(stdout=stdout, stderr=stderr):
                result = subprocess.CompletedProcess([], code, stdout, stderr)
                with patch.dict(os.environ, {"RELEASE_SHA": "source"}), patch.object(Path, "read_text", return_value=package), patch.object(module.subprocess, "run", return_value=result) as run:
                    if fails:
                        with self.assertRaises(RuntimeError):
                            module.main()
                    else:
                        module.main()
                    self.assertEqual(run.call_count, 1 + int(publish))


    @unittest.skipUnless((SCRIPTS / "publish-npm.py").exists(), "not an npm destination")
    def test_duplicate_version_requires_same_source_commit(self):
        """Do not mislabel another commit's npm upload as a successful retry."""
        module = load("publish-npm")
        package = json.dumps({"name": "fixture", "version": "1.0.1"})
        result = subprocess.CompletedProcess([], 0, '{"version":"1.0.1","gitHead":"other-source"}', "")
        with patch.dict(os.environ, {"RELEASE_SHA": "source"}), patch.object(Path, "read_text", return_value=package), patch.object(module.subprocess, "run", return_value=result) as run:
            with self.assertRaisesRegex(ValueError, "different source commit"):
                module.main()
            self.assertEqual(run.call_count, 1)


class ChromeTests(unittest.TestCase):
    """Check asynchronous store uploads with mocked official API responses."""

    @unittest.skipUnless((SCRIPTS / "publish-chrome.py").exists(), "not a Chrome destination")
    def test_upload_and_submission_states(self):
        """Handle immediate success, delayed success, failures and already submitted versions."""
        module = load("publish-chrome")
        cases = [([{}, {"uploadState": "SUCCEEDED"}, {"state": "PENDING_REVIEW"}], False, 3), ([{}, {"uploadState": "IN_PROGRESS"}, {"lastAsyncUploadState": "SUCCEEDED"}, {"state": "PENDING_REVIEW"}], False, 4), ([{}, {"uploadState": "FAILED"}], True, 2), ([{}, {"uploadState": "SUCCEEDED"}, {"state": "REJECTED"}], True, 3), ([{"submittedItemRevisionStatus": {"state": "PENDING_REVIEW", "distributionChannels": [{"crxVersion": "1.0.1"}]}}], False, 1)]
        for responses, fails, count in cases:
            with self.subTest(responses=responses):
                with patch.object(module, "request", side_effect=responses) as request, patch.object(module.time, "sleep"), patch.object(Path, "read_bytes", return_value=b"zip"):
                    if fails:
                        with self.assertRaises(RuntimeError):
                            module.publish("token", "publishers/p/items/i", Path("archive.zip"), "1.0.1")
                    else:
                        module.publish("token", "publishers/p/items/i", Path("archive.zip"), "1.0.1")
                    self.assertEqual(request.call_count, count)


class PipelineIntegrationTests(unittest.TestCase):
    """Exercise real worktrees and local remote tags without any external publication."""

    def setUp(self):
        """Prepare a local Git remote and two commits adopted by the release pipeline."""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.root = self.folder / "source"
        self.root.mkdir()
        self.remote = self.folder / "remote.git"
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Release Test")
        self.git("config", "user.email", "release@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        subprocess.run(["git", "init", "--bare", str(self.remote)], check=True, capture_output=True)
        self.git("remote", "add", "origin", str(self.remote))
        (self.root / "seed").write_text("seed")
        self.commit("anchor")
        self.anchor = self.git("rev-parse", "HEAD")
        (self.root / ".release.json").write_text(json.dumps({"base": "1.0.0", "anchor": self.anchor, "json": [], "plists": []}))
        (self.root / "scripts").mkdir()
        shutil.copy(SCRIPTS / "version.py", self.root / "scripts/version.py")
        (self.root / "scripts/publish.sh").write_text('#!/bin/bash\nset -eu\nprintf "%s\\n" "$RELEASE_VERSION" >> "$RELEASE_TEST_LOG"\ngit tag "$RELEASE_TAG" "$RELEASE_SHA"\ngit push origin "refs/tags/$RELEASE_TAG"\n')
        self.commit("adopt automation")
        (self.root / "feature").write_text("next")
        self.commit("next")
        self.tip = self.git("rev-parse", "HEAD")
        self.event = self.folder / "event.json"
        self.event.write_text(json.dumps({"before": self.tip, "forced": False}))
        self.log = self.folder / "published"
        self.environment = {"GITHUB_EVENT_PATH": str(self.event), "GITHUB_SHA": self.tip, "RELEASE_TARGET": "fixture", "RELEASE_TEST_LOG": str(self.log)}
        self.release = load("release")
        self.release.ROOT = self.root

    def git(self, *args):
        """Keep every test Git operation inside its disposable fixture."""
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True, stderr=subprocess.PIPE).strip()

    def commit(self, message):
        """Record source changes with real commit identities."""
        self.git("add", ".")
        self.git("commit", "-m", message)

    def test_replay_batches_and_retry_checkpoints(self):
        """Backfill skipped pushes and do not republish completed versions on retry."""
        with patch.dict(os.environ, self.environment):
            self.release.main()
            self.release.main()
        self.assertEqual(self.log.read_text().splitlines(), ["1.0.1", "1.0.2"])
        self.assertEqual(len(self.git("worktree", "list", "--porcelain").split("worktree ")) - 1, 1)

    def test_failed_publish_cleans_up_and_reports_failure(self):
        """Failed destinations must remain visible and cannot leak worktrees."""
        original_run = subprocess.run

        def fail_publish(arguments, **kwargs):
            """Fail only the destination command while retaining real Git worktree operations."""
            if arguments[0] == "bash":
                raise subprocess.CalledProcessError(1, "publish")
            return original_run(arguments, **kwargs)

        with patch.dict(os.environ, self.environment), patch.object(self.release.subprocess, "run", side_effect=fail_publish):
            with self.assertRaisesRegex(RuntimeError, "Unpublished failed commits"):
                self.release.main()
        self.assertFalse(self.log.exists())
        self.assertEqual(len(self.git("worktree", "list", "--porcelain").split("worktree ")) - 1, 1)

    def test_later_passing_fix_supersedes_failed_commit(self):
        """A broken integration must not block its fix or later downgrade the registry."""
        original_run = subprocess.run
        attempts = []

        def fail_first_publish(arguments, **kwargs):
            """Simulate one bad source revision and a subsequent valid fix."""
            if arguments[0] == "bash":
                attempts.append(kwargs["env"]["RELEASE_VERSION"])
                if len(attempts) == 1:
                    raise subprocess.CalledProcessError(1, "publish")
            return original_run(arguments, **kwargs)

        with patch.dict(os.environ, self.environment):
            with patch.object(self.release.subprocess, "run", side_effect=fail_first_publish):
                with self.assertRaisesRegex(RuntimeError, "Unpublished failed commits"):
                    self.release.main()
            self.release.main()
        self.assertEqual(attempts, ["1.0.1", "1.0.2"])
        self.assertEqual(self.log.read_text().splitlines(), ["1.0.2"])

    def test_conflicting_tag_is_rejected(self):
        """Different commits must never share an already published version."""
        self.git("tag", "fixture-v1.0.1", self.anchor)
        self.git("push", "origin", "refs/tags/fixture-v1.0.1")
        with patch.dict(os.environ, self.environment):
            with self.assertRaisesRegex(ValueError, "another commit"):
                self.release.main()
        self.assertFalse(self.log.exists())

    def test_force_push_event_is_rejected(self):
        """Refuse release history rewrites even when its new tip looks valid."""
        self.event.write_text(json.dumps({"forced": True}))
        with patch.dict(os.environ, self.environment):
            with self.assertRaisesRegex(ValueError, "force-pushed"):
                self.release.main()


class MacGateTests(unittest.TestCase):
    """Confirm native releases cannot bypass absent production prerequisites."""

    def test_missing_signing_prerequisites_prevent_publication(self):
        """Execute the real publishing entrypoint with credentials deliberately absent."""
        config = json.loads((SCRIPTS.parent / ".release.json").read_text())
        if not config["plists"] and "release.json" not in config["json"]:
            self.skipTest("not a native macOS destination")
        with tempfile.TemporaryDirectory() as folder:
            fake_tools = Path(folder)
            sentinel = fake_tools / "published"
            gh = fake_tools / "gh"
            gh.write_text('#!/bin/sh\ntouch "' + str(sentinel) + '"\n')
            gh.chmod(0o755)
            environment = dict(os.environ, RELEASE_VERSION="1.0.1", RELEASE_SHA="fixture", RELEASE_TAG="macos-v1.0.1", SIGNING_IDENTITY="", VIDEOOPTIM_SIGN_IDENTITY="", NOTARY_PROFILE="", VIDEOOPTIM_NOTICES="", APP_COPYRIGHT="")
            environment["PATH"] = str(fake_tools) + os.pathsep + environment["PATH"]
            result = subprocess.run(["bash", str(SCRIPTS / "publish.sh")], cwd=SCRIPTS.parent, env=environment, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(sentinel.exists())


class MarketplaceGateTests(unittest.TestCase):
    """Keep the existing security audit in the Marketplace publication gate."""

    def test_security_failure_prevents_marketplace_publication(self):
        """A failing dependency audit must stop before the extension can be published."""
        if not (SCRIPTS / "test-runner.test.cjs").exists():
            self.skipTest("not a Marketplace destination")
        with tempfile.TemporaryDirectory() as folder:
            tools = Path(folder)
            sentinel = tools / "published"
            npm = tools / "npm"
            npm.write_text('#!/bin/sh\nif [ "$1" = "audit" ]; then exit 1; fi\nexit 0\n')
            npm.chmod(0o755)
            for name in ["gh", "npx"]:
                tool = tools / name
                tool.write_text('#!/bin/sh\ntouch "' + str(sentinel) + '"\n')
                tool.chmod(0o755)
            environment = dict(os.environ, RELEASE_VERSION="1.0.1", RELEASE_SHA="fixture", RELEASE_TAG="vscode-v1.0.1")
            environment["PATH"] = str(tools) + os.pathsep + environment["PATH"]
            result = subprocess.run(["bash", str(SCRIPTS / "publish.sh")], cwd=SCRIPTS.parent, env=environment, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(sentinel.exists())


if __name__ == "__main__":
    unittest.main()
