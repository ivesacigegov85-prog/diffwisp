"""Offline build checks using fixture archives only, on every platform."""

import hashlib
import io
import json
import zipfile
from unittest.mock import patch

from tools import build_windows as portable

from .support import Sandbox


class PortableTests(Sandbox):
    def test_cache_is_verified_in_offline_mode(self):
        data = b"expected bytes"
        lock = self.put(
            "lock.json",
            json.dumps({"input": {"sha256": hashlib.sha256(data).hexdigest()}}),
        )
        with patch.object(portable, "LOCK", lock), patch("urllib.request.urlopen") as fetch:
            with self.assertRaisesRegex(SystemExit, "Missing cached"):
                portable.inputs(self.root, True)
            self.put("input", data + b"bad")
            with self.assertRaisesRegex(SystemExit, "checksum"):
                portable.inputs(self.root, True)
            item = self.put("input", data)
            self.assertEqual(portable.inputs(self.root, True), {"input": item})
            fetch.assert_not_called()

    def test_paths_cannot_escape_or_overwrite(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            for name in ("../out", "/file", "d:/file", "a\\b", "dir/../file", "a//b"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    portable._add(archive, name, b"")
            portable._add(archive, "file", b"")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                portable._add(archive, "file", b"again")

    def test_layout_is_stable_and_isolated(self):
        runtime = self.root / "runtime.zip"
        wheel = self.root / "app.whl"
        with zipfile.ZipFile(runtime, "w") as src:
            src.writestr("python314._pth", b"external")
            src.writestr("LICENSE.txt", b"license bytes")
        with zipfile.ZipFile(wheel, "w") as src:
            src.writestr("diffwisp/__main__.py", b"fixture")
        sources = {portable.RUNTIME: runtime, "file.txt": self.put("file.txt", b"attribution")}
        output = self.root / "result.zip"
        portable.build(output, wheel, [], sources)
        first = output.read_bytes()
        portable.build(output, wheel, [], sources)
        self.assertEqual(output.read_bytes(), first)
        with zipfile.ZipFile(output) as result:
            self.assertEqual(
                result.read("Diffwisp/runtime/python314._pth").splitlines(),
                [b"python314.zip", b".", b"app"],
            )
            self.assertEqual(result.read("Diffwisp/runtime/LICENSE.txt"), b"license bytes")
            self.assertEqual(result.read("Diffwisp/notices/file.txt"), b"attribution")
            self.assertEqual(result.read("Diffwisp/runtime/app/diffwisp/__main__.py"), b"fixture")
            self.assertIn(b"\r\n", result.read("Diffwisp/Review.cmd"))
            self.assertIn(b"-I -X utf8", result.read("Diffwisp/diffwisp.cmd"))

    def test_reject_non_flat_wheel(self):
        wheel = self.root / "app.whl"
        with zipfile.ZipFile(wheel, "w") as src:
            src.writestr("pkg.data/scripts/run", b"fixture")
        with (
            zipfile.ZipFile(io.BytesIO(), "w") as output,
            self.assertRaisesRegex(ValueError, "flat wheels"),
        ):
            portable._archive(output, wheel, "runtime/app/")
