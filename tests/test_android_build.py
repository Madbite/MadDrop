import shlex
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import configure_android_build as configurator  # noqa: E402  (scripts/ is on the path)

SPEC = """\
[app]
title = MadDrop
package.name = MadDrop
package.domain = org.MadDrop
source.dir = .
android.permissions = INTERNET
android.entrypoint = org.qtproject.qt.android.bindings.QtActivity
p4a.bootstrap = qt
p4a.extra_args = --qt-libs=Core,Gui --load-local-libs= --init-classes=
"""

ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


class ConfigureAndroidBuildTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.spec = self.root / "buildozer.spec"
        self.spec.write_text(SPEC, encoding="utf-8")

    def tearDown(self) -> None:
        self.directory.cleanup()

    def configured(self) -> str:
        self.assertEqual(configurator.main([str(self.root)]), 0)
        return self.spec.read_text(encoding="utf-8")

    def value(self, key: str) -> str:
        for line in self.spec.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{key} = "):
                return line.split(" = ", 1)[1]
        self.fail(f"{key} is missing from the spec")

    def test_every_hook_is_written(self) -> None:
        self.configured()
        self.assertEqual(self.value("package.domain"), "org.maddrop")
        self.assertEqual(self.value("package.name"), "maddrop")
        self.assertEqual(
            self.value("android.entrypoint"), "org.maddrop.maddrop.MadDropActivity"
        )
        self.assertEqual(self.value("android.add_src"), "android/src")
        self.assertEqual(
            self.value("android.manifest.intent_filters"),
            "android/intent_filters.xml",
        )
        self.assertIn("FOREGROUND_SERVICE_DATA_SYNC", self.value("android.permissions"))
        self.assertIn("POST_NOTIFICATIONS", self.value("android.permissions"))
        self.assertIn("wheels", self.value("source.exclude_dirs"))

    def test_running_twice_changes_nothing(self) -> None:
        first = self.configured()
        second = self.configured()
        self.assertEqual(first, second)
        self.assertEqual(second.count("--native-service="), 1)

    def test_unrelated_lines_survive(self) -> None:
        text = self.configured()
        self.assertIn("title = MadDrop", text)
        self.assertIn("p4a.bootstrap = qt", text)
        self.assertIn("--qt-libs=Core,Gui", text)

    def test_the_old_entrypoint_is_replaced_not_duplicated(self) -> None:
        text = self.configured()
        self.assertNotIn("org.qtproject.qt.android.bindings.QtActivity", text)
        self.assertEqual(text.count("android.entrypoint ="), 1)

    def test_missing_spec_is_reported_without_a_traceback(self) -> None:
        self.spec.unlink()
        with mock.patch("sys.stderr"):
            self.assertEqual(configurator.main([str(self.root)]), 1)

    def test_the_service_argument_is_one_token(self) -> None:
        self.configured()
        tokens = shlex.split(self.value("p4a.extra_args"))
        services = [t for t in tokens if t.startswith("--native-service=")]
        self.assertEqual(len(services), 1)
        self.assertEqual(services[0].split("=", 1)[1], configurator.SERVICE_ATTRIBUTES)

    def test_the_service_attributes_make_a_valid_manifest_entry(self) -> None:
        # python-for-android renders the value inside `<service android:name="..."/>`.
        rendered = (
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">'
            f'<application><service android:name="{configurator.SERVICE_ATTRIBUTES}" />'
            "</application></manifest>"
        )
        service = ET.fromstring(rendered).find("./application/service")
        self.assertIsNotNone(service)
        assert service is not None
        self.assertEqual(service.get(f"{ANDROID_NS}name"),
                         "org.maddrop.maddrop.MadDropService")
        self.assertEqual(service.get(f"{ANDROID_NS}exported"), "false")
        self.assertEqual(service.get(f"{ANDROID_NS}stopWithTask"), "true")
        self.assertEqual(service.get(f"{ANDROID_NS}foregroundServiceType"), "dataSync")


if __name__ == "__main__":
    unittest.main()
