# MadDrop

MadDrop is a native PySide6 desktop app for discovering nearby devices and sending files directly over a local network. Discovery uses mDNS; file contents travel over a TLS-encrypted connection between the two devices. The recipient must accept each transfer before file data is sent. No cloud storage or external service is used, and the optional account is stored on this device only.

## Download

Every release is built by `.github/workflows/release.yml` on a Windows runner and attached to the GitHub release.

- Releases page: `https://github.com/Madbite/MadDrop/releases/latest`
- Permanent link for a website download button: `https://github.com/Madbite/MadDrop/releases/latest/download/MadDrop-Setup.exe`

The second URL always serves the newest published release, so a download button on a website can point at it once and never needs updating. The versioned installer (`MadDrop-Setup-<version>.exe`) is attached to the same release for direct links.

## Branding

The desktop app uses the supplied MadDrop mark and its electric-blue `#006FFF` on a near-black palette. The cropped transparent app logo and Windows icon are in `src/maddrop/assets/`.

## Run on Windows

Install Python 3.11 or newer, then from this folder run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m maddrop
```

To build the portable app folder and a per-user Windows setup installer:

```powershell
python -m pip install -e ".[windows-build]"
# Install Inno Setup 6 once, then:
.\scripts\build_windows.ps1
```

The installer is created at `dist\installer\MadDrop-Setup-0.3.0.exe`. The portable app folder is `dist\MadDrop`. To create only the portable folder without Inno Setup, run `.\scripts\build_windows.ps1 -PortableOnly`.

The setup is unsigned, so Windows SmartScreen may show a warning during testing. Windows may also ask you to allow MadDrop on private networks. Allow it only for a network you trust; discovery needs local multicast, and transfers need an inbound TCP connection. Public-network access is not required.

## Publishing a release

Bump `version` in `pyproject.toml`, `__version__` in `src/maddrop/__init__.py` and `AppVersion` in `scripts/MadDrop.iss` (plus `uv lock` if you use uv), then push a matching tag:

```powershell
git tag v0.3.0
git push origin v0.3.0
```

The workflow runs the tests, builds `dist\MadDrop` with PyInstaller, compiles the installer with Inno Setup, and attaches both the versioned and the stable `MadDrop-Setup.exe` to the release.

## Android

An Android build is produced by `.github/workflows/android.yml` (Actions → Android → Run workflow). It is separate from the desktop release so a failure there cannot block a Windows build. The APK is attached as a workflow artifact rather than to a release, because it has not yet been run on a device.

Phones rarely receive mDNS multicast, so discovery can show nothing. There are two ways in without it:

- On the computer, open the device menu → **Pair a phone (QR code)…** and scan the code with the phone. It encodes `maddrop://<address>:<port>`, so the phone's camera (or MadDrop on the phone) can open it.
- Or type the address: device menu → **Connect by address…**.

The certificate the address presents is pinned from then on; if it changes the app says so instead of trusting it. Saved addresses survive restarts.

While the app is open it also runs a foreground service, so receiving keeps working with the screen off or the app in the background. A low-priority "MadDrop is ready" notification is shown for as long as that service runs; it survives rotation, and goes away when MadDrop is swiped off the screen.

The build is then checked: the workflow reads the manifest straight out of the built APK and fails if the activity, the service, its permission or the `maddrop://` link is missing. It works that way because python-for-android regenerates the manifest from `buildozer.spec` on every build, so anything added to the generated Gradle project alone would not survive.

Received files go where the phone's Files app can see them: `Download/MadDrop` where the system still allows direct writes, otherwise `Android/media/<package>/MadDrop`, and private app storage only as a last resort.

Android needs `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE`, `CHANGE_WIFI_MULTICAST_STATE`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_DATA_SYNC` and `POST_NOTIFICATIONS`. The workflow installs SDK 35 and NDK r28c, lets `pyside6-android-deploy` write its `buildozer.spec`, then `scripts/configure_android_build.py` puts all of it into that spec: the permissions, `MadDropActivity` (a `QtActivity` subclass that starts the service), the Java sources, the `maddrop://` intent filter and the service declaration. buildozer then builds one APK from that spec.

Still unproven because no device or Android SDK was available here: the APK has never been built, installed or run, no QR code has been scanned by a real camera, and the foreground service, its notification and the receive-folder choice have not been exercised on Android. The first Actions run is the real test. Android 14 also limits `dataSync` foreground services to about six hours a day.

## Accounts and Premium

An account is optional and local: a username and an email address saved to `profile.json` next to the device identity. There is no server, no password, and no verification — nothing leaves the device.

Registering shows the Premium prompt. Premium is **$3.99/month with the first month at $1**, and it removes the free plan's **4 GB per-transfer cap** so a batch may use the full 50 GB protocol maximum. No payment provider is connected in this build: choosing Premium switches the plan on for the local device and says so plainly, without pretending a charge happened.

Before a transfer starts, the receive folder's free space is compared with the total size. If the files will not fit, the accept button is disabled and the reason is shown; if they will leave almost no space, a warning appears but the transfer is still allowed.

## File checks

Every incoming file is inspected on the receiving device before it is handed over, and the result is shown under the transfer in **Recent transfers**.

The check never leaves the device and never uploads a file anywhere. It reads only the first 1 MiB and the last 64 KiB, so a large transfer is not re-read, and it looks for:

- a program wearing a document's name (a `.jpg` that starts with `MZ`)
- double extensions such as `statement.pdf.exe`
- Office documents carrying macros
- PDFs that run embedded script or launch an action
- archives, which are reported as not inspected

The application is named `.exe`, `.ps1`, `.bat` and similar, so it is flagged rather than silently trusted.

On Windows the check also asks the **Microsoft Defender already installed on the machine** to scan the finished file. That engine keeps its own signature database current and runs locally; MadDrop only reads its exit code. If Defender is missing, the built-in checks still run.

A flagged file is reported, never deleted, so nothing is lost by accident.

## Network notes

- Both devices must have MadDrop open and be on the same Wi-Fi or wired LAN.
- The network must allow mDNS multicast and peer-to-peer device connections. Guest Wi-Fi and client isolation can prevent discovery or transfers.
- Transfers are direct between devices. MadDrop does not route or store file contents.
- Incoming requests show the sender, file names, and total size. Nothing is written until you accept.
- Pairing shows the same 3-digit code on both devices; compare it, then the device is remembered locally and does not need to be paired again.
- Devices running a build from before 0.2 can still send and receive files, but they have no pairing support: the device list marks them "Older MadDrop — update to pair" and the 3-digit code stays unavailable until both devices are updated.
- After you send, a small animation carries each file across to the target device.
- Received files go to `Downloads\MadDrop` by default. Existing files are never overwritten; duplicate names receive a numbered suffix.
- Current transfer limits are 30 GB per file and 50 GB per batch.

## Project layout

- `src/maddrop/core/identity.py` — local TLS device identity and network address selection
- `src/maddrop/core/inspection.py` — offline checks on incoming files
- `src/maddrop/core/pairing.py` — 3-digit pairing codes, key-possession proof, trusted devices
- `src/maddrop/core/network.py` — mDNS discovery, incoming request handling, and safe file writes
- `src/maddrop/core/protocol.py` — protocol validation and filename safety
- `src/maddrop/core/sender.py` — cancellable, streamed outgoing transfers
- `src/maddrop/ui/main_window.py` — native desktop interface
- `src/maddrop/ui/swipe.py` — swipe-to-send rail and the flying file animation
- `scripts/build_windows.ps1` and `scripts/MadDrop.iss` — Windows app and installer build
- `main.py`, `android/` and `scripts/configure_android_build.py` — Android entry point, Java activity and service, intent filter, and the buildozer.spec wiring
- `src/maddrop/assets/` — MadDrop app and installer icons
- `tests/` — protocol checks and a local TLS transfer test

The discovery and transfer protocol is kept separate from the desktop UI so a future Android client can implement the same local-network protocol.
