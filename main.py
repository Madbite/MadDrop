"""Entry point for `pyside6-android-deploy`, which only accepts a root `main.py`.

The desktop app is started with `python -m maddrop`; Android packaging copies this
file into the APK, so it puts `src/` on the path and starts the same app.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from maddrop.app import main  # noqa: E402  (needs the path set above)

if __name__ == "__main__":
    raise SystemExit(main())
