"""Wire MadDrop's foreground service and its maddrop:// link into the APK.

`pyside6-android-deploy` generates a Gradle project on its first pass. A
foreground service is a Java class plus a manifest entry, and a QR code link is
an intent filter; nothing in `buildozer.spec` can add any of them, so this
script edits the generated project between the two build passes.

Every step checks for its own work first, so running it twice is harmless.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SERVICE_SOURCE = Path(__file__).resolve().parent.parent / "android" / "MadDropService.java"
PACKAGE_PLACEHOLDER = "__PACKAGE__"
SERVICE_CLASS = "MadDropService"
SERVICE_ELEMENT = (
    '        <service android:name=".MadDropService"'
    ' android:exported="false"'
    ' android:foregroundServiceType="dataSync" />\n'
)
PERMISSIONS = (
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_DATA_SYNC",
    "android.permission.POST_NOTIFICATIONS",
)
LINK_FILTER = (
    "            <intent-filter>\n"
    '                <action android:name="android.intent.action.VIEW" />\n'
    '                <category android:name="android.intent.category.DEFAULT" />\n'
    '                <category android:name="android.intent.category.BROWSABLE" />\n'
    '                <data android:scheme="maddrop" />\n'
    "            </intent-filter>\n"
)
START_CALL = "        MadDropService.start(this);\n"
START_BLOCK = (
    "        // MadDrop keeps receiving while the app is off screen.\n"
    + START_CALL
    + "        if (android.os.Build.VERSION.SDK_INT >= 33) {\n"
    '            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 47731);\n'
    "        }\n"
)
STOP_CALL = "        MadDropService.stop(this);\n"
_PACKAGE_PATTERN = re.compile(r'package\s*=\s*"([\w.]+)"')
_JAVA_PACKAGE_PATTERN = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
_SUPER_ON_CREATE = re.compile(r"super\.onCreate\([^;]*\);\n")
_SUPER_ON_DESTROY = re.compile(r"super\.onDestroy\([^;]*\);\n")


def find_generated_project(root: Path) -> tuple[Path, Path]:
    """Locate the AndroidManifest and the Activity that Gradle will compile."""
    for manifest in sorted(root.rglob("AndroidManifest.xml")):
        activity = next(iter(sorted(manifest.parent.rglob("*Activity.java"))), None)
        if activity is not None:
            return manifest, activity
    raise RuntimeError(
        "no generated Android project found; run pyside6-android-deploy once first"
    )


def read_package(manifest: Path, activity: Path) -> str:
    block = manifest.read_text(encoding="utf-8")
    match = _PACKAGE_PATTERN.search(block)
    if match is not None:
        return match.group(1)
    match = _JAVA_PACKAGE_PATTERN.search(activity.read_text(encoding="utf-8"))
    if match is not None:
        return match.group(1)
    raise RuntimeError("could not read the app's package name from the generated project")


def install_service_source(directory: Path, package: str) -> Path | None:
    """Copy the Java service in, with this app's package on its first line."""
    source = SERVICE_SOURCE.read_text(encoding="utf-8")
    if PACKAGE_PLACEHOLDER not in source:
        raise RuntimeError(f"{SERVICE_SOURCE} lost its package placeholder")
    source = source.replace(PACKAGE_PLACEHOLDER, package, 1)

    destination = directory / f"{SERVICE_CLASS}.java"
    if destination.exists() and destination.read_text(encoding="utf-8") == source:
        return None
    destination.write_text(source, encoding="utf-8")
    return destination


def add_permissions(text: str) -> str:
    missing = [name for name in PERMISSIONS if name not in text]
    if not missing:
        return text
    lines = "".join(f'    <uses-permission android:name="{name}" />\n' for name in missing)
    index = text.find("<application")
    if index < 0:
        raise RuntimeError("the generated manifest has no <application> element")
    return text[:index] + lines + text[index:]


def add_service(text: str) -> str:
    if f'android:name=".{SERVICE_CLASS}"' in text:
        return text
    index = text.find("</application>")
    if index < 0:
        raise RuntimeError("the generated manifest has no </application> element")
    return text[:index] + SERVICE_ELEMENT + text[index:]


def add_link_filter(text: str) -> str:
    if 'android:scheme="maddrop"' in text:
        return text
    index = text.find("</activity>")
    if index < 0:
        raise RuntimeError("the generated manifest has no </activity> element")
    return text[:index] + LINK_FILTER + text[index:]


def _insert_method(block: str, method: str) -> str:
    index = block.rstrip().rfind("}")
    if index < 0:
        raise RuntimeError("the generated Activity is not a Java class")
    return block[:index] + method + block[index:]


def start_service_in_activity(text: str) -> str:
    """Start the service when the window opens, and stop it when it closes."""
    updated = text
    if START_CALL.strip() not in updated:
        match = _SUPER_ON_CREATE.search(updated)
        if match is not None:
            updated = (
                updated[: match.end()] + START_BLOCK + updated[match.end() :]
            )
        else:
            updated = _insert_method(
                updated,
                "\n    @Override\n"
                "    protected void onCreate(android.os.Bundle savedInstanceState) {\n"
                "        super.onCreate(savedInstanceState);\n"
                + START_BLOCK
                + "    }\n",
            )

    if STOP_CALL.strip() not in updated:
        match = _SUPER_ON_DESTROY.search(updated)
        if match is not None:
            updated = updated[: match.start()] + STOP_CALL + updated[match.start() :]
        else:
            updated = _insert_method(
                updated,
                "\n    @Override\n"
                "    public void onDestroy() {\n"
                + STOP_CALL
                + "        super.onDestroy();\n"
                "    }\n",
            )
    return updated


def patch(root: Path) -> list[str]:
    """Apply every edit, returning a line per change (empty when already done)."""
    manifest_path, activity_path = find_generated_project(root)
    package = read_package(manifest_path, activity_path)
    changes: list[str] = []

    copied = install_service_source(activity_path.parent, package)
    if copied is not None:
        changes.append(f"copied {copied.name} into {copied.parent}")

    manifest = manifest_path.read_text(encoding="utf-8")
    updated = add_service(add_link_filter(add_permissions(manifest)))
    if updated != manifest:
        manifest_path.write_text(updated, encoding="utf-8")
        changes.append("added the service, permissions and the maddrop:// link")

    activity = activity_path.read_text(encoding="utf-8")
    updated_activity = start_service_in_activity(activity)
    if updated_activity != activity:
        activity_path.write_text(updated_activity, encoding="utf-8")
        changes.append(f"start the service from {activity_path.name}")
    return changes


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    root = Path(arguments[0]).resolve() if arguments else Path.cwd()
    try:
        changes = patch(root)
    except (OSError, RuntimeError) as error:
        print(f"Android patch failed: {error}", file=sys.stderr)
        return 1
    for change in changes:
        print(f"Android patch: {change}")
    if not changes:
        print("Android patch: already applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
