import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from datetime import datetime, timedelta


ROOT = Path(__file__).resolve().parents[1]
AGENT_PATH = ROOT / "agent" / "sbin" / "childguard-agent"


def load_agent():
    loader = importlib.machinery.SourceFileLoader("childguard_agent", str(AGENT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class AccountLockOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.LOCKDIR = os.path.join(self.tmp.name, "locks")
        self.agent.LOGDIR = os.path.join(self.tmp.name, "logs")

    def test_never_unlocks_foreign_account_lock(self):
        with mock.patch.object(self.agent, "account_locked", return_value=True), \
             mock.patch.object(self.agent, "run_checked") as run_checked:
            changed = self.agent.account_unlock("matias")

        self.assertFalse(changed)
        run_checked.assert_not_called()

    def test_owned_lock_is_marked_and_can_be_released(self):
        state = {"locked": False}

        def command(*args):
            if args[:2] == ("passwd", "-S"):
                return "matias L 2026-01-01 0 99999 7 -1" if state["locked"] \
                    else "matias P 2026-01-01 0 99999 7 -1"
            if args[:2] == ("usermod", "-L"):
                state["locked"] = True
                return ""
            if args[:2] == ("usermod", "-U"):
                state["locked"] = False
                return ""
            self.fail("comando inesperado: %r" % (args,))

        with mock.patch.object(self.agent, "run_checked", side_effect=command):
            self.assertTrue(self.agent.account_lock("matias"))
            marker = self.agent.account_lock_marker("matias")
            self.assertTrue(os.path.isfile(marker))
            self.assertEqual(os.stat(marker).st_mode & 0o777, 0o600)
            self.assertTrue(self.agent.account_unlock("matias"))

        self.assertFalse(state["locked"])
        self.assertFalse(os.path.exists(marker))

    def test_failed_lock_does_not_leave_false_ownership(self):
        def command(*args):
            if args[:2] == ("passwd", "-S"):
                return "matias P 2026-01-01 0 99999 7 -1"
            if args[:2] == ("usermod", "-L"):
                raise RuntimeError("falha injetada")
            self.fail("comando inesperado: %r" % (args,))

        with mock.patch.object(self.agent, "run_checked", side_effect=command):
            with self.assertRaises(RuntimeError):
                self.agent.account_lock("matias")

        self.assertFalse(os.path.exists(self.agent.account_lock_marker("matias")))

    def test_rejects_user_that_can_escape_state_directory(self):
        with self.assertRaises(ValueError):
            self.agent.account_lock_marker("../../root")


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.BACKUP_DIR = os.path.join(self.tmp.name, "backups")
        self.agent.BACKUP_MANIFEST = os.path.join(self.agent.BACKUP_DIR, "manifest.json")

    def test_atomic_write_sets_content_and_mode(self):
        path = os.path.join(self.tmp.name, "state", "value.json")
        self.agent.atomic_write(path, '{"ok": true}\n', 0o600)

        self.assertEqual(Path(path).read_text(), '{"ok": true}\n')
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(list(Path(path).parent.glob(".childguard-*.tmp")), [])

    def test_restore_removes_file_that_did_not_exist_before(self):
        path = os.path.join(self.tmp.name, "managed.conf")
        self.agent.backup_managed_file(path)
        self.agent.atomic_write(path, "childguard\n")

        self.assertTrue(self.agent.restore_managed_file(path))
        self.assertFalse(os.path.exists(path))
        self.assertFalse(os.path.exists(self.agent.BACKUP_MANIFEST))

    def test_restore_recovers_previous_content_and_mode(self):
        path = os.path.join(self.tmp.name, "managed.conf")
        Path(path).write_text("original\n")
        os.chmod(path, 0o640)
        self.agent.backup_managed_file(path)
        self.agent.atomic_write(path, "childguard\n", 0o644)

        self.assertTrue(self.agent.restore_managed_file(path))
        self.assertEqual(Path(path).read_text(), "original\n")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)

    def test_non_consuming_restore_survives_disable_enable_cycle(self):
        path = os.path.join(self.tmp.name, "resolved.conf")
        Path(path).write_text("original\n")
        self.agent.backup_managed_file(path)
        self.agent.atomic_write(path, "enabled\n")

        self.agent.restore_managed_file(path, consume=False)
        self.assertEqual(Path(path).read_text(), "original\n")
        self.agent.atomic_write(path, "enabled-again\n")
        self.agent.restore_managed_file(path)

        self.assertEqual(Path(path).read_text(), "original\n")
        self.assertFalse(os.path.exists(self.agent.BACKUP_MANIFEST))

    def test_refuses_to_overwrite_symlink(self):
        target = os.path.join(self.tmp.name, "target")
        link = os.path.join(self.tmp.name, "managed.conf")
        Path(target).write_text("original\n")
        os.symlink(target, link)

        with self.assertRaises(RuntimeError):
            self.agent.backup_managed_file(link)

    def test_operation_lock_rejects_concurrent_mutation(self):
        self.agent.RUNDIR = os.path.join(self.tmp.name, "run")
        self.agent.OP_LOCK = os.path.join(self.agent.RUNDIR, "agent.lock")

        with self.agent.operation_lock():
            with self.assertRaises(RuntimeError):
                with self.agent.operation_lock(timeout=0):
                    pass


class ScreenCommandTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()

    def test_screen_lock_reports_failure_when_all_methods_fail(self):
        with mock.patch.object(self.agent, "_as_user", return_value=(None, [])), \
             mock.patch.object(self.agent, "graphical_sessions",
                               return_value=[{"id": "7", "active": True, "idle": False}]), \
             mock.patch.object(self.agent, "run_checked",
                               side_effect=RuntimeError("falha injetada")):
            with self.assertRaises(RuntimeError):
                self.agent.screen_lock("matias")


class InvocationAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()

    def test_rejects_internal_command_reached_through_sudo(self):
        with mock.patch.object(self.agent.os, "geteuid", return_value=0), \
             mock.patch.dict(self.agent.os.environ, {"SUDO_USER": "parent"}):
            with self.assertRaises(SystemExit):
                self.agent.authorize_invocation("prepare-uninstall")

    def test_allows_public_command_reached_through_sudo(self):
        with mock.patch.object(self.agent.os, "geteuid", return_value=0), \
             mock.patch.dict(self.agent.os.environ, {"SUDO_USER": "parent"}):
            self.agent.authorize_invocation("lock")


class InputValidationTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()

    def test_normalizes_unicode_and_leading_dot(self):
        self.assertEqual(self.agent.normalize_domain(".Exemplo.COM."), "exemplo.com")
        self.assertEqual(self.agent.normalize_domain("ação.example"), "xn--ao-siap.example")

    def test_rejects_dnsmasq_directive_injection(self):
        with self.assertRaises(ValueError):
            self.agent.normalize_domain("example.com\nconf-file=/tmp/evil")

    def test_rejects_invalid_domain_labels(self):
        for value in ("", "-example.com", "example..com", "example.com/path"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.agent.normalize_domain(value)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()

    def test_rejects_out_of_range_and_ambiguous_times(self):
        for value in ("9:00-10:00", "24:01-01:00", "12:60-13:00", "10:00-10:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.agent.parse_window(value)

    def test_full_day_includes_last_minute(self):
        policy = {"schedule": {"mon": ["00:00-24:00"]}}
        allowed, remaining, _ = self.agent.schedule_eval(
            policy, datetime(2026, 6, 22, 23, 59))

        self.assertTrue(allowed)
        self.assertEqual(remaining, 1)

    def test_overnight_window_continues_on_next_day(self):
        policy = {"schedule": {"mon": ["23:00-01:00"], "tue": []}}

        self.assertEqual(self.agent.schedule_eval(
            policy, datetime(2026, 6, 22, 23, 30))[:2], (True, 90))
        self.assertEqual(self.agent.schedule_eval(
            policy, datetime(2026, 6, 23, 0, 30))[:2], (True, 30))
        self.assertEqual(self.agent.schedule_eval(
            policy, datetime(2026, 6, 23, 1, 0))[:2], (False, None))

    def test_overlapping_windows_use_latest_end(self):
        policy = {"schedule": {"mon": ["10:00-11:00", "10:30-12:00"]}}
        allowed, remaining, _ = self.agent.schedule_eval(
            policy, datetime(2026, 6, 22, 10, 45))

        self.assertTrue(allowed)
        self.assertEqual(remaining, 75)

    def test_accepts_portuguese_day_aliases(self):
        self.assertEqual(self.agent.normalize_day("seg"), "mon")
        self.assertEqual(self.agent.normalize_day("sab"), "sat")
        self.assertEqual(self.agent.normalize_day("dom"), "sun")


class GracePeriodTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()
        self.now = datetime(2026, 6, 22, 20, 0)
        self.computed = {
            "over_budget": True,
            "in_window": True,
            "paused": False,
            "limit_min": 120,
        }

    def test_starts_grace_then_blocks_after_deadline(self):
        state = {"grace_started_at": 0, "grace_reason": "",
                 "hibernate_last_attempt": 0}
        policy = {"grace_min": 2}

        block, remaining, reason, began = self.agent.grace_eval(
            policy, state, self.computed, self.now, "on")
        self.assertEqual((block, remaining, reason, began), (False, 120, "budget", True))

        block, remaining, _, began = self.agent.grace_eval(
            policy, state, self.computed, self.now + timedelta(seconds=120), "on")
        self.assertEqual((block, remaining, began), (True, 0, False))

    def test_zero_grace_blocks_immediately(self):
        state = {"grace_started_at": 0, "grace_reason": ""}
        block, remaining, reason, _ = self.agent.grace_eval(
            {"grace_min": 0}, state, self.computed, self.now, "on")

        self.assertEqual((block, remaining, reason), (True, 0, "budget"))

    def test_pause_clears_running_grace(self):
        state = {"grace_started_at": self.now.timestamp() - 30,
                 "grace_reason": "budget", "hibernate_last_attempt": 10}
        computed = dict(self.computed, paused=True)
        result = self.agent.grace_eval({"grace_min": 2}, state, computed, self.now, "on")

        self.assertFalse(result[0])
        self.assertEqual(state["grace_started_at"], 0)
        self.assertEqual(state["hibernate_last_attempt"], 0)


class PolicyValidationTests(unittest.TestCase):
    def setUp(self):
        self.agent = load_agent()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent.PROFILES = os.path.join(self.tmp.name, "profiles")
        self.agent.LIB = os.path.join(self.tmp.name, "lib")
        self.agent.LOGDIR = os.path.join(self.tmp.name, "logs")
        os.makedirs(self.agent.PROFILES)

    def test_default_profile_matches_schema(self):
        with open(ROOT / "agent" / "profile.default.json") as f:
            policy = self.agent.validate_policy(json.load(f))

        self.assertEqual(policy["enforce"], "observe")

    def test_uses_last_good_policy_when_primary_is_corrupted(self):
        path = os.path.join(self.agent.PROFILES, "matias.json")
        valid = {"enforce": "observe", "daily_limit_min": 90,
                 "schedule": {"mon": ["09:00-18:00"]}}
        Path(path).write_text(json.dumps(valid))
        first = self.agent.load_policy("matias")
        Path(path).write_text("{not-json")

        fallback = self.agent.load_policy("matias")

        self.assertEqual(first, fallback)
        self.assertEqual(fallback["daily_limit_min"], 90)

    def test_without_last_good_policy_fails_closed(self):
        path = os.path.join(self.agent.PROFILES, "matias.json")
        Path(path).write_text('{"enforce":"invalid"}')

        fallback = self.agent.load_policy("matias")

        self.assertEqual(fallback["enforce"], "on")
        self.assertEqual(fallback["schedule"], {})

    def test_rejects_invalid_policy_domain(self):
        with self.assertRaises(ValueError):
            self.agent.validate_policy({"web": {"block": ["ok.com\nserver=evil"]}})


if __name__ == "__main__":
    unittest.main()
