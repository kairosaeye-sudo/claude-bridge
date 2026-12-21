from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bridge.cua import CuaClient, PermissionDenied


class CuaClientTests(unittest.TestCase):
    def _fake(self, body: str) -> tuple[Path, Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        script = Path(tmp.name) / "fake-cua"
        script.write_text("#!/bin/bash\n" + body)
        script.chmod(0o755)
        return script, Path(tmp.name)

    def test_builds_flags_and_parses_json(self):
        script, tmp = self._fake(
            'if [ "$1" = "status" ]; then echo "Cua Driver daemon is running"; exit 0; fi\n'
            'printf "%s\\n" "$@" > "$ARGS_FILE"\n'
            'echo \'{"windows": [{"window_id": 1, "pid": 2, "app_name": "Claude", '
            '"title": "t", "bounds": {}, "z_index": 1, "is_on_screen": true}]}\'\n'
        )
        client = CuaClient(binary=str(script))
        import os

        os.environ["ARGS_FILE"] = str(tmp / "args.txt")
        windows = client.list_windows(on_screen_only=True)
        self.assertEqual(len(windows), 1)
        args = (tmp / "args.txt").read_text().splitlines()
        self.assertIn("--on-screen-only", args)
        self.assertNotIn("True", args)

    def test_omits_false_booleans(self):
        script, tmp = self._fake(
            'if [ "$1" = "status" ]; then echo "Cua Driver daemon is running"; exit 0; fi\n'
            'printf "%s\\n" "$@" > "$ARGS_FILE"\n'
            "echo '{\"elements\": []}'\n"
        )
        client = CuaClient(binary=str(script))
        import os

        os.environ["ARGS_FILE"] = str(tmp / "args.txt")
        client.get_window_state(1, 2)
        args = (tmp / "args.txt").read_text().splitlines()
        self.assertNotIn("--include-screenshot", args)
        self.assertNotIn("False", args)

    def test_permission_pending_maps_to_permission_denied(self):
        script, _ = self._fake(
            'if [ "$1" = "status" ]; then echo "Cua Driver daemon is running"; exit 0; fi\n'
            'echo "permissions_pending: macOS Accessibility" >&2\nexit 1\n'
        )
        client = CuaClient(binary=str(script))
        with self.assertRaises(PermissionDenied):
            client.list_windows()


if __name__ == "__main__":
    unittest.main()
