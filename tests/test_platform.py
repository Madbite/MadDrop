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

    def test_android_package_name_is_read_from_the_data_path(self) -> None:
        with mock.patch.object(
            platform_support,
            "data_directory",
            return_value=Path("/data/user/0/org.example.maddrop/files/MadDrop"),
        ):
            self.assertEqual(platform_support.android_package_name(), "org.example.maddrop")
        with mock.patch.object(
            platform_support, "data_directory", return_value=Path("/data/data/com.example/files")
        ):
            self.assertEqual(platform_support.android_package_name(), "com.example")
        with mock.patch.object(
            platform_support, "data_directory", return_value=Path("/tmp/not-android")
        ):
            self.assertEqual(platform_support.android_package_name(), "")

    def test_android_saves_where_the_files_app_can_find_it(self) -> None:
        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/x"}):
            with mock.patch.object(
                platform_support, "ANDROID_DOWNLOAD", "/storage/emulated/0/Download"
            ):
                with mock.patch.object(platform_support, "_is_writable", return_value=True):
                    self.assertEqual(
                        platform_support.default_receive_directory(),
                        Path("/storage/emulated/0/Download/MadDrop"),
                    )

    def test_android_uses_the_media_folder_when_download_is_blocked(self) -> None:
        def only_media(path: Path) -> bool:
            return "Android/media" in str(path)

        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/x"}):
            with mock.patch.object(platform_support, "_is_writable", side_effect=only_media):
                with mock.patch.object(
                    platform_support,
                    "data_directory",
                    return_value=Path("/data/user/0/org.maddrop/files"),
                ):
                    self.assertEqual(
                        platform_support.default_receive_directory(),
                        Path("/storage/emulated/0/Android/media/org.maddrop/MadDrop"),
                    )

    def test_android_falls_back_to_private_storage_last(self) -> None:
        private = Path("/data/user/0/org.maddrop/files")
        with mock.patch.dict(os.environ, {"ANDROID_ARGUMENT": "/data/x"}):
            with mock.patch.object(platform_support, "_is_writable", return_value=False):
                with mock.patch.object(
                    platform_support, "data_directory", return_value=private
                ):
                    self.assertEqual(
                        platform_support.default_receive_directory(), private / "received"
                    )

    def test_ios_never_looks_in_android_folders(self) -> None:
        def refuse(path: Path) -> bool:
            raise AssertionError(f"probed {path} on iOS")

        with mock.patch.object(platform_support, "is_ios", return_value=True):
            with mock.patch.object(platform_support, "is_android", return_value=False):
                with mock.patch.object(platform_support, "_is_writable", side_effect=refuse):
                    with mock.patch.object(
                        platform_support, "data_directory", return_value=Path("/ios/data")
                    ):
                        self.assertEqual(
                            platform_support.default_receive_directory(),
                            Path("/ios/data/received"),
                        )

    def test_data_directory_is_created_by_the_identity_layer(self) -> None:
        from maddrop.core.identity import app_data_directory

        self.assertTrue(isinstance(app_data_directory(), Path))


if __name__ == "__main__":
    unittest.main()
