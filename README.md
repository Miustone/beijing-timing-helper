# Beijing 00:00 Timing Helper (+ ADB Auto-Tap)

A lightweight, open-source desktop tool for **Windows, Linux & macOS** (pure Python — **zero external `pip` packages** required to run) designed to help you hit **00:00:00 Beijing Time (UTC+8)** with millisecond accuracy.

Built for the **100% official Xiaomi HyperOS bootloader unlock process** — no account logins, no token extraction, and no API spoofing. It syncs directly with NTP atomic clocks and either gives you a visual/audio cue or fires a single, sub-millisecond-timed **ADB tap** (USB or Wi-Fi) on the **Apply for unlocking** button in the Xiaomi Community app.

---

## Features

- **Cross-Platform (Windows, Linux & macOS):** Download a standalone binary from [Releases](../../releases) or run `beijing_timer.py` directly from source.
- **True NTP Atomic Clock Sync:** Queries `time.google.com`, `pool.ntp.org`, `ptbtime1.ptb.de`, and `ptbtime2.ptb.de` directly — ignores inaccurate system clocks and displays clock offset + round-trip latency (RTT).
- **Automatic Re-Sync:** Refreshes NTP time automatically 2 minutes before midnight Beijing Time.
- **Automatic Timezone & DST Handling:** Live **Beijing Time (UTC+8)** alongside your **local time** down to the millisecond:
  - **UTC:** `16:00:00`
  - **CET (UTC+1) / CEST (UTC+2):** `17:00:00` / `18:00:00`
  - **EST (UTC-5) / EDT (UTC-4):** `11:00:00` / `12:00:00`
- **Adjustable Lead Time (ms):** Compensates for network latency (and human reaction time when tapping manually).
- **Visual & Native Audio Countdown:** Beep cues at `5 – 4 – 3 – 2 – 1`, followed by a green flash and high-pitched tone at `0.000` (native audio via `winsound` on Windows, `afplay` on macOS, and PipeWire/PulseAudio/ALSA on Linux).
- **10-Second Practice Mode:** Safely test your setup and measure manual reaction time using the `Space` key.
- **Precision ADB Auto-Tap (USB & Wi-Fi):**
  - **One-click button auto-detection** (`com.mi.global.bbs:id/btnApply` / *"Apply for unlocking"*) via `uiautomator dump`.
  - **One-click USB-to-Wi-Fi switch (`tcpip 5555`)** or direct Wireless Debugging connect via `IP:Port`.
  - **Pre-warmed `adb shell` pipe** + dedicated high-precision trigger thread (<1 ms dispatch jitter).
  - Automatic HyperOS permission check for `persist.security.adbinput`.

---

## Installation & Requirements

### Option 1: Prebuilt Standalone Binaries (Easiest)

Download the latest build for your OS from the **[Releases](../../releases)** page (built automatically via GitHub Actions with `SHA256SUMS.txt`):

- **Windows (x64):** Double-click `Beijing-Timing-Helper-Windows-x64.exe`
- **Linux (x64):**
  ```bash
  chmod +x Beijing-Timing-Helper-Linux-x64
  ./Beijing-Timing-Helper-Linux-x64
  ```
- **macOS (Apple Silicon):** Unzip `Beijing-Timing-Helper-macOS-arm64.zip`. Since the app is open-source and not Apple-notarized, clear the quarantine attribute once before opening:
  ```bash
  xattr -cr "Beijing Timing Helper.app"
  open "Beijing Timing Helper.app"
  ```

### Option 2: Run from Source (Python 3.10+)

No `pip install` needed — uses only Python's standard library (`tkinter`).

- **Windows:** Double-click **`start_timer.bat`** (or run `python beijing_timer.py`).
- **Linux:** Ensure Tkinter is installed, then run **`./start_timer.sh`** (or `python3 beijing_timer.py`):
  ```bash
  # Ubuntu / Debian / Mint
  sudo apt install python3-tk

  # Arch Linux / CachyOS / SteamOS
  sudo pacman -S tk

  # Fedora
  sudo dnf install python3-tkinter
  ```
- **macOS:** Run `python3 beijing_timer.py` (if using Homebrew Python, install Tkinter with `brew install python-tk`).

### Optional: Requirements for ADB Auto-Tap

1. **Install ADB (Android Platform Tools):**
   - **Windows:** `winget install Google.PlatformTools`
   - **macOS:** `brew install --cask android-platform-tools`
   - **Ubuntu / Debian:** `sudo apt install android-tools-adb` *(add user to `plugdev` if needed)*
   - **Arch Linux:** `sudo pacman -S android-tools`
   - **Fedora:** `sudo dnf install android-tools`
2. **On your Xiaomi / POCO / Redmi phone**, enable in **Developer Options**:
   - **USB debugging**
   - **USB debugging (Security settings)** *(mandatory on HyperOS, otherwise Android blocks `adb shell input tap`)*
   - *(Optional, for cable-free setup)* **Wireless debugging**

---

## Quick Start

1. Launch the tool and check the top status bar to confirm **`NTP OK`** is green.

### Mode A: Manual Tapping (No ADB Needed)

1. Set **Lead Time** to **`-500 ms` to `-700 ms`** (reaction time + network latency).
2. Click **Start 10-Second Test** and press **`Space`** as soon as the panel turns green to measure your reaction time.
3. Shortly before `00:00:00 Beijing Time`, open the Xiaomi Community app to the unlock button and tap when **`TAP NOW!`** flashes green.

### Mode B: Precision Single-Tap via ADB (USB or Wi-Fi)

1. **Connect via USB** (lowest, most consistent jitter) and click **Refresh**. Your phone should appear with `USB Debugging (Security): ACTIVE`.
   - **Optional — Switch to Wi-Fi:** Click **`USB -> Wi-Fi (Port 5555)`**. Once `connected` appears, unplug USB and select the `IP:5555` device.
   - **Direct Wireless Debugging:** Enter the `IP:Port` shown on your phone into *Wi-Fi ADB* and click **Connect**.
2. On your phone, open **Xiaomi Community App → Me → Unlock bootloader** so the **Apply for unlocking** button is visible.
3. Click **Auto-Detect Button** — the exact `X / Y` coordinates are detected automatically.
4. Set **Lead Time** to **`-200 ms` to `-350 ms`**.
5. **Keep your phone screen awake** and check **ARM ADB Auto-Tap**.
6. At `0.000`, the tool sends a single `input tap X Y` command and automatically disarms itself.

---

## Pre-Midnight Checklist

- [ ] Mi Account is at least **30 days old** and Xiaomi Community app region is set to **Global**.
- [ ] Tool launched ~5 minutes before `00:00 Beijing Time`, **`NTP OK`** is green.
- [ ] Phone connected (USB or Wi-Fi), `USB Debugging (Security): ACTIVE`.
- [ ] Xiaomi Community app open on the **Unlock bootloader** page, screen staying awake.
- [ ] Button coordinates verified via **Auto-Detect Button**.
- [ ] **ARM ADB Auto-Tap** checked.

---

## Troubleshooting

- **`USB debugging (Security settings) is OFF`:** Enable it in HyperOS Developer Options (requires a signed-in Mi Account and an inserted SIM card).
- **`adb not found`:** Install Android Platform Tools for your OS (see above) and restart the app.
- **Linux USB device not detected (`no permissions`):** Install `android-udev` (Arch) or `android-sdk-platform-tools-common` (Debian/Ubuntu), reconnect USB, and accept the RSA prompt on your phone.
- **macOS says the app is "damaged" or from an unidentified developer:** Run `xattr -cr "Beijing Timing Helper.app"` in Terminal to remove the macOS Gatekeeper quarantine flag.
- **Button not found:** Make sure the phone is unlocked and the Xiaomi Community app is in the foreground on the *Unlock bootloader* page.
- **App says "Quota limit reached":** Check *Developer Options → Mi Unlock Status → Add account and device* anyway — the app occasionally shows a false quota error even when approval went through.

---

## Repository Files

| File | Description |
| --- | --- |
| `beijing_timer.py` | Main cross-platform application (Tkinter GUI, SNTP client, high-precision trigger, ADB control) |
| `scripts/generate_icons.py` | Generates `.ico`, `.icns`, and `.png` app icons during CI builds (or converts custom `assets/icon.png`) |
| `start_timer.bat` | Windowless Windows launcher (`pythonw.exe`) |
| `start_timer.sh` | Linux launcher with `tkinter` availability check |
| `.github/workflows/release.yml` | Automated Windows, Linux & macOS builds with GitHub Releases + `SHA256SUMS.txt` |
| `README.md` | Documentation & checklist |
