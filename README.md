# Beijing 00:00 Timing Helper (+ ADB Auto-Tap)

A lightweight, open-source desktop tool for **Windows & Linux** (pure Python — **zero external `pip` packages**) designed to help you hit **00:00:00 Beijing Time (UTC+8)** with millisecond accuracy.

Built for the **100% official Xiaomi HyperOS bootloader unlock process** — no account logins, no token extraction, and no API spoofing. It syncs directly with NTP atomic clocks and either gives you a visual/audio cue or fires a single, sub-millisecond-timed **ADB tap** (USB or Wi-Fi) on the **Apply for unlocking** button in the Xiaomi Community app.

---

## Features

- **Cross-Platform (Windows & Linux):** Download a standalone binary from [Releases](../../releases) or run `beijing_timer.py` directly from source.
- **True NTP Atomic Clock Sync:** Queries `time.google.com`, `pool.ntp.org`, `ptbtime1.ptb.de`, and `ptbtime2.ptb.de` directly — ignores inaccurate system clocks and shows offset + round-trip latency (RTT).
- **Automatic Re-Sync:** Refreshes NTP time automatically 2 minutes before midnight Beijing Time.
- **Automatic Timezone & DST Handling:** Live **Beijing Time (UTC+8)** alongside your **local time** down to the millisecond:
  - **UTC:** `16:00:00`
  - **CET (UTC+1) / CEST (UTC+2):** `17:00:00` / `18:00:00`
  - **EST (UTC-5) / EDT (UTC-4):** `11:00:00` / `12:00:00`
- **Adjustable Lead Time (ms):** Compensates for network latency (and human reaction time when tapping manually).
- **Visual & Audio Countdown:** Beep cues at `5 – 4 – 3 – 2 – 1`, followed by a green flash and high-pitched tone at `0.000`.
- **10-Second Practice Mode:** Safely test your setup and measure manual reaction time using the `Space` key.
- **Precision ADB Auto-Tap (USB & Wi-Fi):**
  - **One-click button auto-detection** (`com.mi.global.bbs:id/btnApply` / *"Apply for unlocking"*) via `uiautomator dump`.
  - **One-click USB-to-Wi-Fi switch (`tcpip 5555`)** or direct Wireless Debugging connect via `IP:Port`.
  - **Pre-warmed `adb shell` pipe** + dedicated high-precision trigger thread (<1 ms dispatch jitter).
  - Automatic HyperOS permission check for `persist.security.adbinput`.

---

## Installation & Requirements

### Option 1: Prebuilt Standalone Binaries (Easiest)

Download the latest binary for your OS from the **[Releases](../../releases)** page:
- **Windows:** Double-click `Beijing-Timing-Helper-Windows-x64.exe`
- **Linux:**
  ```bash
  chmod +x Beijing-Timing-Helper-Linux-x64
  ./Beijing-Timing-Helper-Linux-x64
