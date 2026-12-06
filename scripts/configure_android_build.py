"""Point the generated `buildozer.spec` at MadDrop's Android pieces.

`pyside6-android-deploy` writes a `buildozer.spec` from its own defaults, and
python-for-android rebuilds the Gradle project from that spec on every build.
Editing the generated Gradle project is therefore useless: it is replaced. What
survives is the spec, so this script puts the Android wiring into the spec's
supported hooks instead:

  android.entrypoint          MadDropActivity (a QtActivity subclass) instead of
                              Qt's own activity, so the service is started
  android.add_src             compiles the Java service and that activity
  android.manifest.intent_filters  the `maddrop://` VIEW filter
  android.permissions         the network, multicast and notification permissions
  p4a.extra_args              `--native-service`, which declares the service

python-for-android renders `<service android:name="{{ name }}" />`, so the
service's attributes ride along in the name argument. The built APK is checked
afterwards, so a change in that behaviour fails the build instead of shipping a
MadDrop without background receiving.

Run it after the deployer has generated the spec, before the build. Running it
twice changes nothing.
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

PACKAGE_DOMAIN = "org.maddrop"
PACKAGE_NAME = "maddrop"
ACTIVITY = "org.maddrop.maddrop.MadDropActivity"
JAVA_SOURCE_DIRECTORY = "android/src"
INTENT_FILTERS = "android/intent_filters.xml"
PERMISSIONS = (
    "INTERNET",
    "ACCESS_NETWORK_STATE",
    "ACCESS_WIFI_STATE",
    "CHANGE_WIFI_MULTICAST_STATE",
    "FOREGROUND_SERVICE",
    "FOREGROUND_SERVICE_DATA_SYNC",
    "POST_NOTIFICATIONS",
)
# python-for-android renders the value of --native-service inside
# `<service android:name="..."/>`, so the closing quote and the attributes travel
# with the class name.
SERVICE_ATTRIBUTES = (
    'org.maddrop.maddrop.MadDropService"'
    ' android:exported="false"'
    ' android:stopWithTask="true"'
    ' android:foregroundServiceType="dataSync'
)

VALUES = {
    "package.domain": PACKAGE_DOMAIN,
    "package.name": PACKAGE_NAME,
    "android.entrypoint": ACTIVITY,
    "android.add_src": JAVA_SOURCE_DIRECTORY,
    "android.manifest.intent_filters": INTENT_FILTERS,
    "android.permissions": ",".join(PERMISSIONS),
    # The downloaded wheels are hundreds of megabytes and the Android sources are
    # compiled separately; neither belongs inside the APK.
    "source.exclude_dirs": "wheels, dist, android, tests, .github",
}
_KEY = re.compile(r"^\s*([\w.]+)\s*=(.*)$")


def find_spec(root: Path) -> Path:
    spec = root / "buildozer.spec"
    if not spec.exists():
        raise RuntimeError(
            "no buildozer.spec found; run pyside6-android-deploy --init first"
        )
    return spec


def set_value(lines: list[str], key: str, value: str) -> list[str]:
    """Replace the first `key = ...` line and drop any duplicates."""
    updated: list[str] = []
    written = False
    for line in lines:
        match = _KEY.match(line)
        if match is not None and match.group(1) == key:
            if not written:
                updated.append(f"{key} = {value}")
                written = True
            continue
        updated.append(line)
    if not written:
        updated.append(f"{key} = {value}")
    return updated


def current_value(lines: list[str], key: str) -> str:
    for line in lines:
        match = _KEY.match(line)
        if match is not None and match.group(1) == key:
            return match.group(2).strip()
    return ""


def native_service_argument() -> str:
    # Quoted as one token: buildozer splits p4a.extra_args with shlex.
    return shlex.quote(f"--native-service={SERVICE_ATTRIBUTES}")


def add_native_service(lines: list[str]) -> list[str]:
    existing = current_value(lines, "p4a.extra_args")
    if "--native-service=" in existing:
        return lines
    argument = native_service_argument()
    combined = f"{existing} {argument}".strip()
    return set_value(lines, "p4a.extra_args", combined)


def configure(root: Path) -> list[str]:
    spec = find_spec(root)
    original = spec.read_text(encoding="utf-8").splitlines()
    lines = original
    for key, value in VALUES.items():
        lines = set_value(lines, key, value)
    lines = add_native_service(lines)
    if lines == original:
        return []
    spec.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [f"{key} = {value}" for key, value in VALUES.items()] + [
        "p4a.extra_args gained --native-service"
    ]


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    root = Path(arguments[0]).resolve() if arguments else Path.cwd()
    try:
        changes = configure(root)
    except (OSError, RuntimeError) as error:
        print(f"Android configuration failed: {error}", file=sys.stderr)
        return 1
    for change in changes:
        print(f"Android configuration: {change}")
    if not changes:
        print("Android configuration: already applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
