import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ExampleTests(unittest.TestCase):
    def test_langmem_import_from_examples_directory(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from langmem import create_manage_memory_tool; import langmem_example",
            ],
            cwd=ROOT / "examples",
            check=True,
            timeout=45,
        )

    def test_redis_bound_to_loopback(self):
        import yaml

        compose = yaml.safe_load((ROOT / "examples/docker-compose.yml").read_text())
        self.assertEqual(compose["services"]["redis"]["ports"], ["127.0.0.1:6379:6379"])

    def test_supervisor_shutdown_is_scoped(self):
        for name in ("mcp_server/README.md", "7.mcp_server.ipynb"):
            source = (ROOT / name).read_text()
            self.assertNotIn("pkill -f supervisord", source, name)
            self.assertIn("supervisorctl -c ./mcp_supervisor.conf", source, name)
