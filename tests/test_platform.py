from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from maddrop.core import platform_support


class PlatformTests(unittest.TestCase):
    def test_desktop_reports_itself_as_desktop(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANDROID_ARGUMENT", None)
            if sys.platform not in {"android", "ios"}:
                self.assertFalse(platform_support.is_mobile())

    def test_android_environment_is_detected(self) -> None:
        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/user/0/x/files"}):
            self.assertTrue(platform_support.is_android())
            self.assertTrue(platform_support.is_mobile())

    def test_mobile_keeps_data_and_downloads_together(self) -> None:
        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/x"}):
            data = platform_support.data_directory()
            received = platform_support.default_receive_directory()
            self.assertEqual(received, data / "received")
            self.assertFalse(platform_support.supports_folder_picker())

    def test_desktop_downloads_go_to_a_user_visible_folder(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANDROID_ARGUMENT", None)
            if sys.platform in {"android", "ios"}:
                self.skipTest("mobile host")
            self.assertTrue(platform_support.supports_folder_picker())
            self.assertEqual(
                platform_support.default_receive_directory().name, "MadDrop"
            )

    def test_dialog_widths_fit_a_phone(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANDROID_ARGUMENT", None)
            if sys.platform not in {"android", "ios"}:
                self.assertEqual(platform_support.dialog_minimum_width(470), 470)
        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/x"}):
            self.assertEqual(platform_support.dialog_minimum_width(470), 320)

    def test_data_directory_is_created_by_the_identity_layer(self) -> None:
        from maddrop.core.identity import app_data_directory

        self.assertTrue(isinstance(app_data_directory(), Path))


if __name__ == "__main__":
    unittest.main()
