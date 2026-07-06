import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "scripts" / "setup-controller.sh"


class ControllerSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.identity = self.home / "controller-key"
        self.identity.write_text("private-test-placeholder\n")
        Path(str(self.identity) + ".pub").write_text("ssh-ed25519 TEST desktop\n")

    def run_setup(self, *extra):
        env = dict(os.environ, HOME=str(self.home))
        return subprocess.run(
            [str(SETUP),
             "--profile", "matias",
             "--host", "satelite",
             "--hostname", "192.168.0.39",
             "--ssh-user", "moises",
             "--child-user", "matias",
             "--identity", str(self.identity), *extra],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )

    def test_creates_controller_config_idempotently(self):
        first = self.run_setup()
        second = self.run_setup()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)

        ssh_config = (self.home / ".ssh/config").read_text()
        host_config = (self.home / ".ssh/config.d/childguard-satelite.conf").read_text()
        children = (self.home / ".config/childguard/children.conf").read_text()

        self.assertEqual(ssh_config.count("Include ~/.ssh/config.d/*.conf"), 1)
        self.assertIn("HostName 192.168.0.39", host_config)
        self.assertIn("User moises", host_config)
        self.assertEqual(children.count("matias"), 2)  # perfil e usuário remoto
        self.assertTrue((self.home / ".local/bin/childguard").is_symlink())

    def test_requires_destination(self):
        env = dict(os.environ, HOME=str(self.home))
        result = subprocess.run(
            [str(SETUP), "--hostname", "", "--ssh-user", "moises"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("informe --hostname", result.stderr)


if __name__ == "__main__":
    unittest.main()
