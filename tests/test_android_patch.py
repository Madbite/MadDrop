from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import patch_android_project as patcher  # noqa: E402

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.example.maddrop"
    android:versionCode="1">
    <uses-permission android:name="android.permission.INTERNET" />
    <application android:label="MadDrop" android:hardwareAccelerated="true">
        <activity android:name="org.qtproject.qt.android.bindings.QtActivity"
            android:configChanges="orientation">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

ACTIVITY = """package org.example.maddrop;

import android.os.Bundle;

public class MadDropActivity extends org.qtproject.qt.android.bindings.QtActivity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
    }
}
"""


class PatchProjectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        source = self.root / "android" / "app" / "src" / "main"
        self.package_dir = source / "java" / "org" / "example" / "maddrop"
        self.package_dir.mkdir(parents=True)
        (source / "AndroidManifest.xml").write_text(MANIFEST, encoding="utf-8")
        self.activity = self.package_dir / "MadDropActivity.java"
        self.activity.write_text(ACTIVITY, encoding="utf-8")
        self.manifest = source / "AndroidManifest.xml"

    def test_first_run_adds_the_service_permissions_and_link(self) -> None:
        changes = patcher.patch(self.root)
        self.assertEqual(len(changes), 3)

        manifest = self.manifest.read_text(encoding="utf-8")
        for permission in patcher.PERMISSIONS:
            self.assertIn(permission, manifest)
        self.assertIn('android:name=".MadDropService"', manifest)
        self.assertIn('android:stopWithTask="true"', manifest)
        self.assertIn('android:foregroundServiceType="dataSync"', manifest)
        self.assertIn('android:scheme="maddrop"', manifest)
        self.assertEqual(manifest.count("<application"), 1)

        service = (self.package_dir / "MadDropService.java").read_text(encoding="utf-8")
        self.assertTrue(service.startswith("package org.example.maddrop;"))
        self.assertNotIn(patcher.PACKAGE_PLACEHOLDER, service)

        activity = self.activity.read_text(encoding="utf-8")
        self.assertIn("MadDropService.start(this);", activity)
        # Nothing may stop it from the Activity: a rotation or memory pressure
        # calls onDestroy, and stopping there ends background receiving.
        self.assertNotIn("MadDropService.stop(", activity)
        # The original super calls must survive, and only once each.
        self.assertEqual(activity.count("super.onCreate(savedInstanceState);"), 1)
        self.assertEqual(activity.count("super.onDestroy();"), 1)

    def test_running_twice_changes_nothing(self) -> None:
        patcher.patch(self.root)
        manifest = self.manifest.read_text(encoding="utf-8")
        activity = self.activity.read_text(encoding="utf-8")
        self.assertEqual(patcher.patch(self.root), [])
        self.assertEqual(self.manifest.read_text(encoding="utf-8"), manifest)
        self.assertEqual(self.activity.read_text(encoding="utf-8"), activity)

    def test_an_activity_without_the_hooks_still_gets_them(self) -> None:
        self.activity.write_text(
            "package org.example.maddrop;\n\npublic class MadDropActivity {\n}\n",
            encoding="utf-8",
        )
        patcher.patch(self.root)
        activity = self.activity.read_text(encoding="utf-8")
        self.assertIn("MadDropService.start(this);", activity)
        self.assertIn("protected void onCreate(", activity)
        self.assertNotIn("MadDropService.stop(", activity)
        self.assertEqual(activity.count("{"), activity.count("}"))

    def test_a_prefix_permission_does_not_hide_the_plain_one(self) -> None:
        # FOREGROUND_SERVICE is a prefix of FOREGROUND_SERVICE_DATA_SYNC, so a
        # substring test would think the plain permission was already declared.
        manifest = self.manifest.read_text(encoding="utf-8").replace(
            "    <uses-permission",
            '    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC" />\n'
            "    <uses-permission",
            1,
        )
        self.manifest.write_text(manifest, encoding="utf-8")
        patcher.patch(self.root)
        patched = self.manifest.read_text(encoding="utf-8")
        self.assertEqual(
            patched.count('android:name="android.permission.FOREGROUND_SERVICE"'), 1
        )
        self.assertEqual(
            patched.count('android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"'),
            1,
        )

    def test_a_missing_project_is_reported(self) -> None:
        with self.assertRaises(RuntimeError):
            patcher.patch(self.root / "nowhere")

    def test_main_reports_the_failure_without_a_traceback(self) -> None:
        self.assertEqual(patcher.main([str(self.root / "nowhere")]), 1)


if __name__ == "__main__":
    unittest.main()
