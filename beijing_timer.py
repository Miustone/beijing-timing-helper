"""
Beijing Midnight Timing Helper + ADB Auto-Tap (USB & WLAN)
----------------------------------------------------------
Präzises, NTP-synchronisiertes Desktop-Tool für Windows (zero external dependencies).
- Synchronisiert direkt per SNTP/NTP gegen PTB-Atomuhr / Google / pool.ntp.org
- Rechnet exakt 00:00:00 Beijing Time (UTC+8) in lokale Zeit (MEZ/MESZ) um
- Optionaler präziser ADB-Single-Tap (USB oder WLAN) mit vorgewärmter ADB-Shell
  und High-Resolution-Trigger-Thread (<1 ms Zeitgenauigkeit)
- Automatische Erkennung des Buttons „Anfrage zur Freischaltung“
  (com.mi.global.bbs:id/btnApply) per uiautomator dump
"""

import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
import tkinter as tk
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from tkinter import ttk

try:
    import winsound
except ImportError:
    winsound = None


NTP_EPOCH_DELTA = 2208988800  # 1900-01-01 -> 1970-01-01 in seconds
NTP_SERVERS = [
    "ptbtime1.ptb.de",
    "ptbtime2.ptb.de",
    "time.google.com",
    "pool.ntp.org",
]
BEIJING_TZ = timezone(timedelta(hours=8))

# Standard-Koordinaten vom POCO F8 Ultra (1200x2608, com.mi.global.bbs:id/btnApply)
DEFAULT_TAP_X = 600
DEFAULT_TAP_Y = 2414

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_adb() -> str | None:
    """Sucht adb.exe im PATH oder in typischen Windows-Installationspfaden."""
    found = shutil.which("adb")
    if found:
        return found

    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
        os.path.expandvars(r"%USERPROFILE%\platform-tools\adb.exe"),
        r"C:\platform-tools\adb.exe",
        r"C:\adb\adb.exe",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path

    winget_root = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
    if os.path.isdir(winget_root):
        for root_dir, _, files in os.walk(winget_root):
            if "adb.exe" in files:
                return os.path.join(root_dir, "adb.exe")
    return None


def run_adb(
    adb_path: str,
    args: list[str],
    serial: str | None = None,
    timeout: float = 8.0,
) -> subprocess.CompletedProcess:
    cmd = [adb_path]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def query_ntp_once(server: str, timeout: float = 2.0) -> tuple[float, float]:
    """Führt eine einzelne SNTP-Abfrage aus -> (offset_sec, rtt_sec)."""
    packet = bytearray(48)
    packet[0] = 0x23

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        t1_wall = time.time()
        t1_mono = time.perf_counter()
        sock.sendto(packet, (server, 123))
        data, _ = sock.recvfrom(1024)
        t4_mono = time.perf_counter()

    if len(data) < 48:
        raise ValueError("Ungültige NTP-Antwort")

    t4_wall = t1_wall + (t4_mono - t1_mono)
    unpacked = struct.unpack("!12I", data[:48])
    t2 = (unpacked[8] - NTP_EPOCH_DELTA) + unpacked[9] / 2**32
    t3 = (unpacked[10] - NTP_EPOCH_DELTA) + unpacked[11] / 2**32

    delay = (t4_wall - t1_wall) - (t3 - t2)
    offset = ((t2 - t1_wall) + (t3 - t4_wall)) / 2.0
    return offset, max(0.0, delay)


def sync_ntp_best() -> tuple[float, float, str]:
    """Fragt mehrere NTP-Server ab und wählt die Messung mit geringster RTT."""
    best: tuple[float, float, str] | None = None
    last_err: Exception | None = None

    for server in NTP_SERVERS:
        for _ in range(2):
            try:
                offset, delay = query_ntp_once(server, timeout=1.5)
                if best is None or delay < best[1]:
                    best = (offset, delay, server)
            except Exception as exc:
                last_err = exc
        if best is not None and best[1] < 0.04:
            break

    if best is None:
        raise RuntimeError(f"NTP-Synchronisation fehlgeschlagen: {last_err}")
    return best


def parse_apply_button(xml_text: str) -> tuple[int, int, str] | None:
    """Findet com.mi.global.bbs:id/btnApply oder passenden Button-Text im XML."""
    start = xml_text.find("<?xml")
    if start == -1:
        start = xml_text.find("<hierarchy")
    if start == -1:
        return None
    root = ET.fromstring(xml_text[start:])

    best_node = None
    for node in root.iter("node"):
        rid = node.attrib.get("resource-id", "")
        text = node.attrib.get("text", "")
        if rid == "com.mi.global.bbs:id/btnApply":
            best_node = node
            break
        if any(
            kw in text.lower()
            for kw in ("anfrage zur freischaltung", "apply for unlocking", "beantragen")
        ):
            best_node = node

    if best_node is None:
        return None

    bounds = best_node.attrib.get("bounds", "")
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds)
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    label = best_node.attrib.get("text") or best_node.attrib.get("resource-id")
    return cx, cy, label


class TimingHelperApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Beijing 00:00 Timing-Helper + ADB Auto-Tap")
        self.root.geometry("690x820")
        self.root.minsize(640, 760)
        self.root.configure(bg="#12141a")

        # Monotonic-anchored NTP clock state
        self.lock = threading.Lock()
        self.anchor_mono = time.perf_counter()
        self.anchor_utc = time.time()
        self.ntp_synced = False
        self.ntp_offset_ms = 0.0
        self.ntp_delay_ms = 0.0
        self.ntp_server = "—"

        # ADB state
        self.adb_path = find_adb()
        self.adb_devices: list[str] = []
        self.selected_device = tk.StringVar(value="")
        self.wifi_addr_var = tk.StringVar(value="")
        self.tap_x_var = tk.IntVar(value=DEFAULT_TAP_X)
        self.tap_y_var = tk.IntVar(value=DEFAULT_TAP_Y)
        self.adb_armed = tk.BooleanVar(value=False)
        self.adb_input_ok: bool | None = None
        self.adb_shell_proc: subprocess.Popen | None = None
        self.adb_shell_serial: str | None = None

        # Target & test state
        self.lead_ms = tk.IntVar(value=250)
        self.sound_enabled = tk.BooleanVar(value=True)
        self.test_target_utc: float | None = None
        self.test_go_time_mono: float | None = None
        self.last_beep_second: int | None = None
        self.go_triggered_for_target: float | None = None
        self.flash_until_mono: float = 0.0
        self.last_flash_text: str = "JETZT TIPPEN!"
        self.auto_resynced_for_target: float | None = None

        # High-precision trigger thread control
        self.trigger_thread: threading.Thread | None = None
        self.trigger_cancel = threading.Event()
        self.trigger_target_armed: float | None = None

        self._build_ui()
        self.root.bind("<space>", self._on_space_press)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.start_ntp_sync()
        self.refresh_adb_devices()
        self._tick()

    def now_utc(self) -> float:
        with self.lock:
            return self.anchor_utc + (time.perf_counter() - self.anchor_mono)

    def _build_ui(self) -> None:
        bg = "#12141a"
        card = "#1c202a"
        fg = "#eef1f7"
        muted = "#94a0b8"
        accent = "#4f8cff"

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background=card, troughcolor="#2a3040")
        style.configure(
            "TCombobox",
            fieldbackground="#262c3a",
            background="#262c3a",
            foreground=fg,
        )

        # Header
        header = tk.Frame(self.root, bg=bg)
        header.pack(fill="x", padx=20, pady=(14, 6))

        tk.Label(
            header,
            text="Beijing 00:00 Timing-Helper + ADB",
            font=("Segoe UI", 16, "bold"),
            fg=fg,
            bg=bg,
        ).pack(side="left")

        self.sync_btn = tk.Button(
            header,
            text="NTP neu syncen",
            command=self.start_ntp_sync,
            bg="#262c3a",
            fg=fg,
            activebackground="#343c4f",
            activeforeground=fg,
            relief="flat",
            padx=12,
            pady=5,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.sync_btn.pack(side="right")

        # NTP Status Bar
        self.ntp_status_var = tk.StringVar(value="Synchronisiere mit NTP-Atomuhr …")
        self.ntp_status_lbl = tk.Label(
            self.root,
            textvariable=self.ntp_status_var,
            font=("Consolas", 9),
            fg="#f5c542",
            bg=bg,
            anchor="w",
        )
        self.ntp_status_lbl.pack(fill="x", padx=20, pady=(0, 8))

        # Clocks Row
        clocks = tk.Frame(self.root, bg=bg)
        clocks.pack(fill="x", padx=20, pady=(0, 10))
        clocks.columnconfigure(0, weight=1)
        clocks.columnconfigure(1, weight=1)

        beijing_card = tk.Frame(clocks, bg=card, padx=14, pady=10)
        beijing_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(
            beijing_card,
            text="PEKING (UTC+8)",
            font=("Segoe UI", 9, "bold"),
            fg=muted,
            bg=card,
        ).pack(anchor="w")
        self.beijing_time_var = tk.StringVar(value="--:--:--.---")
        tk.Label(
            beijing_card,
            textvariable=self.beijing_time_var,
            font=("Consolas", 19, "bold"),
            fg=accent,
            bg=card,
        ).pack(anchor="w", pady=(3, 0))

        local_card = tk.Frame(clocks, bg=card, padx=14, pady=10)
        local_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.local_tz_title = tk.StringVar(value="LOKALE ZEIT")
        tk.Label(
            local_card,
            textvariable=self.local_tz_title,
            font=("Segoe UI", 9, "bold"),
            fg=muted,
            bg=card,
        ).pack(anchor="w")
        self.local_time_var = tk.StringVar(value="--:--:--.---")
        tk.Label(
            local_card,
            textvariable=self.local_time_var,
            font=("Consolas", 19, "bold"),
            fg=fg,
            bg=card,
        ).pack(anchor="w", pady=(3, 0))

        # Main Countdown Panel
        self.countdown_panel = tk.Frame(self.root, bg=card, padx=18, pady=14)
        self.countdown_panel.pack(fill="x", padx=20, pady=(0, 10))

        self.mode_var = tk.StringVar(value="COUNTDOWN BIS TIPP-ZEITPUNKT")
        self.mode_lbl = tk.Label(
            self.countdown_panel,
            textvariable=self.mode_var,
            font=("Segoe UI", 10, "bold"),
            fg=muted,
            bg=card,
        )
        self.mode_lbl.pack()

        self.countdown_var = tk.StringVar(value="--:--:--.---")
        self.countdown_lbl = tk.Label(
            self.countdown_panel,
            textvariable=self.countdown_var,
            font=("Consolas", 38, "bold"),
            fg=fg,
            bg=card,
        )
        self.countdown_lbl.pack(pady=(4, 3))

        self.target_detail_var = tk.StringVar(value="")
        self.target_detail_lbl = tk.Label(
            self.countdown_panel,
            textvariable=self.target_detail_var,
            font=("Segoe UI", 9),
            fg=muted,
            bg=card,
        )
        self.target_detail_lbl.pack()

        # Lead-time Controls
        ctrl_card = tk.Frame(self.root, bg=card, padx=16, pady=12)
        ctrl_card.pack(fill="x", padx=20, pady=(0, 10))

        top_ctrl = tk.Frame(ctrl_card, bg=card)
        top_ctrl.pack(fill="x")
        tk.Label(
            top_ctrl,
            text="Vorlauf (Netzlatenz-Ausgleich; für ADB meist 200–350 ms):",
            font=("Segoe UI", 9, "bold"),
            fg=fg,
            bg=card,
        ).pack(side="left")

        self.lead_label_var = tk.StringVar(value="-250 ms")
        tk.Label(
            top_ctrl,
            textvariable=self.lead_label_var,
            font=("Consolas", 11, "bold"),
            fg="#38d996",
            bg=card,
        ).pack(side="right")

        scale = ttk.Scale(
            ctrl_card,
            from_=0,
            to=1500,
            orient="horizontal",
            command=self._on_scale_change,
        )
        scale.set(self.lead_ms.get())
        scale.pack(fill="x", pady=(6, 6))
        self.lead_scale = scale

        presets = tk.Frame(ctrl_card, bg=card)
        presets.pack(fill="x")
        for ms in (0, 150, 250, 350, 500, 700):
            tk.Button(
                presets,
                text=f"-{ms} ms",
                command=lambda v=ms: self._set_lead_ms(v),
                bg="#262c3a",
                fg=fg,
                activebackground="#343c4f",
                activeforeground=fg,
                relief="flat",
                padx=9,
                pady=3,
                font=("Consolas", 9),
                cursor="hand2",
            ).pack(side="left", padx=(0, 5))

        tk.Checkbutton(
            presets,
            text="Ton (5-4-3-2-1-GO)",
            variable=self.sound_enabled,
            bg=card,
            fg=fg,
            selectcolor="#262c3a",
            activebackground=card,
            activeforeground=fg,
            font=("Segoe UI", 9),
        ).pack(side="right")

        # --- ADB AUTO-TAP CARD ---
        adb_card = tk.Frame(self.root, bg=card, padx=16, pady=12)
        adb_card.pack(fill="x", padx=20, pady=(0, 10))

        adb_hdr = tk.Frame(adb_card, bg=card)
        adb_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            adb_hdr,
            text="ADB Auto-Tap (USB & WLAN)",
            font=("Segoe UI", 10, "bold"),
            fg=fg,
            bg=card,
        ).pack(side="left")

        self.arm_btn = tk.Checkbutton(
            adb_hdr,
            text="ADB Auto-Tap SCHARF SCHALTEN",
            variable=self.adb_armed,
            command=self._on_arm_toggle,
            bg=card,
            fg="#ffd166",
            selectcolor="#262c3a",
            activebackground=card,
            activeforeground="#ffd166",
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.arm_btn.pack(side="right")

        # Device selector row
        dev_row = tk.Frame(adb_card, bg=card)
        dev_row.pack(fill="x", pady=(0, 6))
        tk.Label(dev_row, text="Gerät:", font=("Segoe UI", 9), fg=muted, bg=card).pack(
            side="left"
        )
        self.device_combo = ttk.Combobox(
            dev_row,
            textvariable=self.selected_device,
            state="readonly",
            width=26,
        )
        self.device_combo.pack(side="left", padx=(6, 6))
        self.device_combo.bind("<<ComboboxSelected>>", lambda _e: self._check_device_caps())

        tk.Button(
            dev_row,
            text="Aktualisieren",
            command=self.refresh_adb_devices,
            bg="#262c3a",
            fg=fg,
            activebackground="#343c4f",
            activeforeground=fg,
            relief="flat",
            padx=9,
            pady=3,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            dev_row,
            text="USB -> WLAN (Port 5555)",
            command=self.enable_wifi_from_usb,
            bg="#262c3a",
            fg="#7dd3fc",
            activebackground="#343c4f",
            activeforeground="#7dd3fc",
            relief="flat",
            padx=9,
            pady=3,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="right")

        # Direct Wi-Fi ADB connect row
        wifi_row = tk.Frame(adb_card, bg=card)
        wifi_row.pack(fill="x", pady=(0, 6))
        tk.Label(
            wifi_row,
            text="WLAN-ADB (IP:Port):",
            font=("Segoe UI", 9),
            fg=muted,
            bg=card,
        ).pack(side="left")
        tk.Entry(
            wifi_row,
            textvariable=self.wifi_addr_var,
            bg="#262c3a",
            fg=fg,
            insertbackground=fg,
            relief="flat",
            font=("Consolas", 9),
            width=24,
        ).pack(side="left", padx=(6, 6), ipady=3)
        tk.Button(
            wifi_row,
            text="Verbinden",
            command=self.connect_wifi_adb,
            bg="#262c3a",
            fg=fg,
            activebackground="#343c4f",
            activeforeground=fg,
            relief="flat",
            padx=10,
            pady=3,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="left")

        # Coordinates + detect + test tap row
        coord_row = tk.Frame(adb_card, bg=card)
        coord_row.pack(fill="x", pady=(2, 6))
        tk.Label(
            coord_row, text="Button X / Y:", font=("Segoe UI", 9), fg=muted, bg=card
        ).pack(side="left")
        tk.Entry(
            coord_row,
            textvariable=self.tap_x_var,
            bg="#262c3a",
            fg=fg,
            insertbackground=fg,
            relief="flat",
            font=("Consolas", 9),
            width=6,
            justify="center",
        ).pack(side="left", padx=(6, 4), ipady=3)
        tk.Entry(
            coord_row,
            textvariable=self.tap_y_var,
            bg="#262c3a",
            fg=fg,
            insertbackground=fg,
            relief="flat",
            font=("Consolas", 9),
            width=6,
            justify="center",
        ).pack(side="left", padx=(0, 8), ipady=3)

        tk.Button(
            coord_row,
            text="Button automatisch erkennen",
            command=self.detect_apply_button,
            bg="#262c3a",
            fg="#38d996",
            activebackground="#343c4f",
            activeforeground="#38d996",
            relief="flat",
            padx=10,
            pady=3,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            coord_row,
            text="ADB-Latenz messen",
            command=self.measure_adb_latency,
            bg="#262c3a",
            fg=fg,
            activebackground="#343c4f",
            activeforeground=fg,
            relief="flat",
            padx=10,
            pady=3,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="right")

        # ADB Status line
        self.adb_status_var = tk.StringVar(value="Prüfe ADB …")
        self.adb_status_lbl = tk.Label(
            adb_card,
            textvariable=self.adb_status_var,
            font=("Consolas", 8),
            fg=muted,
            bg=card,
            anchor="w",
            wraplength=610,
            justify="left",
        )
        self.adb_status_lbl.pack(fill="x", pady=(2, 0))

        # Practice / Test Card
        test_card = tk.Frame(self.root, bg=card, padx=16, pady=10)
        test_card.pack(fill="x", padx=20, pady=(0, 10))

        btn_row = tk.Frame(test_card, bg=card)
        btn_row.pack(fill="x")

        self.test_btn = tk.Button(
            btn_row,
            text="10-Sekunden-Test starten",
            command=self.toggle_test_mode,
            bg=accent,
            fg="#ffffff",
            activebackground="#3b74e0",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.test_btn.pack(side="left")

        tk.Button(
            btn_row,
            text="Test-Ton",
            command=lambda: self._play_beep(1760, 180),
            bg="#262c3a",
            fg=fg,
            activebackground="#343c4f",
            activeforeground=fg,
            relief="flat",
            padx=10,
            pady=6,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        self.reaction_var = tk.StringVar(
            value="Hinweis: Im 10-Sekunden-Test wird nur geklickt, wenn „ADB Auto-Tap SCHARF“ aktiv ist."
        )
        tk.Label(
            test_card,
            textvariable=self.reaction_var,
            font=("Segoe UI", 9),
            fg=muted,
            bg=card,
            wraplength=610,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        # Footer Hint
        tk.Label(
            self.root,
            text="HyperOS-Pflicht: Entwickleroptionen -> „USB-Debugging (Sicherheitseinstellungen)“ aktivieren, "
            "sonst blockiert Android den ADB-Tap.\nDisplay vor 17:00 Uhr wach halten und die Xiaomi Community App "
            "auf der Seite „Bootloader entsperren“ geöffnet lassen.",
            font=("Segoe UI", 8),
            fg=muted,
            bg=bg,
            justify="left",
        ).pack(fill="x", padx=20, pady=(0, 10))

    # --- ADB helpers ---

    def _set_adb_status(self, text: str, color: str = "#94a0b8") -> None:
        self.adb_status_var.set(text)
        self.adb_status_lbl.configure(fg=color)

    def _close_adb_shell(self) -> None:
        proc = self.adb_shell_proc
        self.adb_shell_proc = None
        self.adb_shell_serial = None
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass

    def _ensure_adb_shell_warm(self, serial: str) -> None:
        """Öffnet eine persistente `adb shell` Pipe, damit beim Auslösen kein Prozess-Start-Overhead entsteht."""
        if not self.adb_path or not serial:
            return
        if (
            self.adb_shell_proc is not None
            and self.adb_shell_proc.poll() is None
            and self.adb_shell_serial == serial
        ):
            return
        self._close_adb_shell()
        try:
            proc = subprocess.Popen(
                [self.adb_path, "-s", serial, "shell"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            self.adb_shell_proc = proc
            self.adb_shell_serial = serial
        except Exception:
            self.adb_shell_proc = None
            self.adb_shell_serial = None

    def _fire_adb_tap(self, serial: str, x: int, y: int) -> tuple[bool, float, str]:
        """Sendet exakt EINEN `input tap x y` über die vorgewärmte Pipe (Fallback: normaler adb-Aufruf)."""
        t0 = time.perf_counter()
        proc = self.adb_shell_proc
        if (
            proc is not None
            and proc.poll() is None
            and proc.stdin is not None
            and self.adb_shell_serial == serial
        ):
            try:
                proc.stdin.write(f"input tap {x} {y}\n")
                proc.stdin.flush()
                dt_ms = (time.perf_counter() - t0) * 1000.0
                return True, dt_ms, f"ADB-Tap ({x}, {y}) per vorgewärmter Pipe gesendet ({dt_ms:.1f} ms)"
            except Exception:
                self._close_adb_shell()

        if not self.adb_path:
            return False, 0.0, "adb.exe nicht gefunden!"
        try:
            res = run_adb(
                self.adb_path,
                ["shell", "input", "tap", str(x), str(y)],
                serial=serial,
                timeout=5.0,
            )
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if res.returncode == 0 and "SecurityException" not in res.stderr:
                return True, dt_ms, f"ADB-Tap ({x}, {y}) gesendet ({dt_ms:.0f} ms)"
            err = (res.stderr or res.stdout).strip()
            return False, dt_ms, f"ADB-Tap fehlgeschlagen: {err}"
        except Exception as exc:
            return False, 0.0, f"ADB-Fehler: {exc}"

    def refresh_adb_devices(self) -> None:
        if not self.adb_path:
            self._set_adb_status(
                "adb.exe nicht gefunden. Bitte Android Platform Tools installieren.",
                "#ff6b6b",
            )
            return
        self._set_adb_status("Suche ADB-Geräte …", "#f5c542")

        def worker() -> None:
            try:
                res = run_adb(self.adb_path, ["devices"], timeout=8.0)
                devs: list[str] = []
                for line in res.stdout.splitlines()[1:]:
                    parts = line.strip().split()
                    if len(parts) >= 2 and parts[1] == "device":
                        devs.append(parts[0])
                self.root.after(0, lambda: self._apply_device_list(devs))
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"ADB-Fehler: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def _apply_device_list(self, devs: list[str]) -> None:
        self.adb_devices = devs
        self.device_combo["values"] = devs
        if devs:
            if self.selected_device.get() not in devs:
                self.selected_device.set(devs[0])
            self._check_device_caps()
        else:
            self.selected_device.set("")
            self._set_adb_status(
                "Kein ADB-Gerät verbunden. Handy per USB anstecken oder WLAN-ADB (IP:Port) verbinden.",
                "#f5c542",
            )

    def _check_device_caps(self) -> None:
        serial = self.selected_device.get()
        if not self.adb_path or not serial:
            return

        def worker() -> None:
            try:
                model = run_adb(
                    self.adb_path, ["shell", "getprop", "ro.product.model"], serial
                ).stdout.strip()
                adb_in = run_adb(
                    self.adb_path,
                    ["shell", "getprop", "persist.security.adbinput"],
                    serial,
                ).stdout.strip()
                route = run_adb(
                    self.adb_path, ["shell", "ip", "route"], serial
                ).stdout
                ip_match = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", route)
                wifi_ip = ip_match.group(1) if ip_match else ""

                self.adb_input_ok = adb_in == "1"
                if self.adb_armed.get():
                    self._ensure_adb_shell_warm(serial)

                def update_ui() -> None:
                    if wifi_ip and not self.wifi_addr_var.get().strip():
                        self.wifi_addr_var.set(f"{wifi_ip}:5555")
                    if adb_in == "1":
                        self._set_adb_status(
                            f"Verbunden: {model or serial} ({serial}) | "
                            f"USB-Debugging (Sicherheit): AKTIV | Button: ({self.tap_x_var.get()}, {self.tap_y_var.get()})",
                            "#38d996",
                        )
                    else:
                        self._set_adb_status(
                            f"Verbunden: {model or serial} ({serial}) | "
                            f"ACHTUNG: „USB-Debugging (Sicherheitseinstellungen)“ ist AUS (persist.security.adbinput={adb_in or '0'})! "
                            f"Bitte in Entwickleroptionen aktivieren.",
                            "#ff6b6b",
                        )

                self.root.after(0, update_ui)
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"Geräte-Check fehlgeschlagen: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def enable_wifi_from_usb(self) -> None:
        serial = self.selected_device.get()
        if not self.adb_path or not serial:
            self._set_adb_status("Erst ein USB-Gerät verbinden.", "#f5c542")
            return
        if ":" in serial:
            self._set_adb_status(f"Bereits per WLAN verbunden ({serial}).", "#38d996")
            return
        self._set_adb_status("Aktiviere WLAN-ADB auf Port 5555 …", "#f5c542")

        def worker() -> None:
            try:
                route = run_adb(self.adb_path, ["shell", "ip", "route"], serial).stdout
                ip_match = re.search(r"src\s+(\d+\.\d+\.\d+\.\d+)", route)
                if not ip_match:
                    self.root.after(
                        0,
                        lambda: self._set_adb_status(
                            "Keine WLAN-IP auf dem Handy gefunden. Ist WLAN an?",
                            "#ff6b6b",
                        ),
                    )
                    return
                ip = ip_match.group(1)
                run_adb(self.adb_path, ["tcpip", "5555"], serial, timeout=8.0)
                time.sleep(1.2)
                conn = run_adb(
                    self.adb_path, ["connect", f"{ip}:5555"], timeout=8.0
                )
                msg = (conn.stdout or conn.stderr).strip()

                def done() -> None:
                    self.wifi_addr_var.set(f"{ip}:5555")
                    self._set_adb_status(
                        f"WLAN-ADB: {msg} — Du kannst das USB-Kabel jetzt abziehen und oben {ip}:5555 wählen.",
                        "#38d996" if "connected" in msg.lower() else "#f5c542",
                    )
                    self.refresh_adb_devices()

                self.root.after(0, done)
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"WLAN-Setup Fehler: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def connect_wifi_adb(self) -> None:
        addr = self.wifi_addr_var.get().strip()
        if not self.adb_path or not addr:
            self._set_adb_status("Bitte IP:Port eingeben (z. B. 192.168.178.42:5555).", "#f5c542")
            return
        self._set_adb_status(f"Verbinde mit {addr} …", "#f5c542")

        def worker() -> None:
            try:
                res = run_adb(self.adb_path, ["connect", addr], timeout=8.0)
                msg = (res.stdout or res.stderr).strip()

                def done() -> None:
                    ok = "connected" in msg.lower()
                    self._set_adb_status(
                        f"WLAN-ADB: {msg}", "#38d996" if ok else "#ff6b6b"
                    )
                    self.refresh_adb_devices()

                self.root.after(0, done)
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"Verbindungsfehler: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def detect_apply_button(self) -> None:
        serial = self.selected_device.get()
        if not self.adb_path or not serial:
            self._set_adb_status("Kein ADB-Gerät ausgewählt.", "#f5c542")
            return
        self._set_adb_status("Lese aktuellen Bildschirm per uiautomator …", "#f5c542")

        def worker() -> None:
            try:
                run_adb(
                    self.adb_path,
                    ["shell", "uiautomator", "dump", "/sdcard/_oneos_ui.xml"],
                    serial,
                    timeout=10.0,
                )
                xml_res = run_adb(
                    self.adb_path,
                    ["shell", "cat", "/sdcard/_oneos_ui.xml"],
                    serial,
                    timeout=8.0,
                )
                run_adb(
                    self.adb_path,
                    ["shell", "rm", "-f", "/sdcard/_oneos_ui.xml"],
                    serial,
                    timeout=5.0,
                )
                found = parse_apply_button(xml_res.stdout)
                if found:
                    cx, cy, label = found

                    def apply_coords() -> None:
                        self.tap_x_var.set(cx)
                        self.tap_y_var.set(cy)
                        self._set_adb_status(
                            f"Button erkannt: „{label}“ -> Koordinaten ({cx}, {cy}) gespeichert!",
                            "#38d996",
                        )

                    self.root.after(0, apply_coords)
                else:
                    self.root.after(
                        0,
                        lambda: self._set_adb_status(
                            "Button nicht auf dem aktuellen Bildschirm gefunden. "
                            "Bitte in der Xiaomi Community App die Seite „Bootloader entsperren“ öffnen.",
                            "#ff6b6b",
                        ),
                    )
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"Erkennung fehlgeschlagen: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def measure_adb_latency(self) -> None:
        serial = self.selected_device.get()
        if not self.adb_path or not serial:
            self._set_adb_status("Kein ADB-Gerät ausgewählt.", "#f5c542")
            return
        self._set_adb_status("Messe ADB-Latenz …", "#f5c542")

        def worker() -> None:
            try:
                times = []
                for _ in range(3):
                    t0 = time.perf_counter()
                    run_adb(self.adb_path, ["shell", "true"], serial, timeout=5.0)
                    times.append((time.perf_counter() - t0) * 1000.0)
                avg_cold = sum(times) / len(times)
                self._ensure_adb_shell_warm(serial)
                self.root.after(
                    0,
                    lambda: self._set_adb_status(
                        f"ADB-Latenz ({serial}): kalt ~{avg_cold:.0f} ms | vorgewärmte Pipe bereit (<5 ms Dispatch).",
                        "#38d996",
                    ),
                )
            except Exception as exc:
                self.root.after(
                    0, lambda: self._set_adb_status(f"Latenz-Messung fehlgeschlagen: {exc}", "#ff6b6b")
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_arm_toggle(self) -> None:
        if self.adb_armed.get():
            serial = self.selected_device.get()
            if not serial:
                self.adb_armed.set(False)
                self._set_adb_status("Erst ein ADB-Gerät verbinden, bevor du scharf schaltest.", "#ff6b6b")
                return
            self._ensure_adb_shell_warm(serial)
            self._arm_precision_trigger()
            self._set_adb_status(
                f"SCHARF GESCHALTET: Einmaliger Tap ({self.tap_x_var.get()}, {self.tap_y_var.get()}) "
                f"auf {serial} bei Countdown 0.000!",
                "#ffd166",
            )
        else:
            self._cancel_precision_trigger()
            self._close_adb_shell()
            self._set_adb_status("ADB Auto-Tap deaktiviert (nur visuelles/akustisches Signal).", "#94a0b8")

    # --- High-precision background trigger (<1 ms jitter) ---

    def _cancel_precision_trigger(self) -> None:
        self.trigger_cancel.set()
        self.trigger_target_armed = None

    def _arm_precision_trigger(self) -> None:
        self._cancel_precision_trigger()
        if not self.adb_armed.get():
            return
        serial = self.selected_device.get()
        if not serial:
            return

        now_ts = self.now_utc()
        if self.test_target_utc is not None:
            target = self.test_target_utc
        else:
            target = self._next_beijing_midnight_utc(now_ts) - (self.lead_ms.get() / 1000.0)

        if target <= now_ts:
            return

        self.trigger_cancel = threading.Event()
        self.trigger_target_armed = target
        cancel_ev = self.trigger_cancel

        def waiter() -> None:
            # Coarse sleep until 250 ms before target
            while not cancel_ev.is_set():
                rem = target - self.now_utc()
                if rem <= 0.25:
                    break
                if rem <= 15.0:
                    self._ensure_adb_shell_warm(serial)
                cancel_ev.wait(min(0.5, rem - 0.2))

            if cancel_ev.is_set():
                return

            # Fine sleep until 15 ms before target
            while not cancel_ev.is_set():
                rem = target - self.now_utc()
                if rem <= 0.015:
                    break
                time.sleep(0.002)

            # Busy-wait for the final 15 ms for sub-millisecond accuracy
            while not cancel_ev.is_set() and self.now_utc() < target:
                pass

            if cancel_ev.is_set():
                return

            x, y = self.tap_x_var.get(), self.tap_y_var.get()
            ok, _dt, msg = self._fire_adb_tap(serial, x, y)
            actual_beijing = datetime.fromtimestamp(self.now_utc(), tz=BEIJING_TZ)
            ts_str = actual_beijing.strftime("%H:%M:%S.") + f"{actual_beijing.microsecond // 1000:03d}"

            def post_ui() -> None:
                self.last_flash_text = "ADB-TAP AUSGELÖST!" if ok else "ADB-FEHLER!"
                self.flash_until_mono = time.perf_counter() + 2.5
                self.adb_armed.set(False)
                self._set_adb_status(
                    f"[{ts_str} Peking] {msg}", "#38d996" if ok else "#ff6b6b"
                )

            self.root.after(0, post_ui)

        self.trigger_thread = threading.Thread(target=waiter, daemon=True)
        self.trigger_thread.start()

    # --- Controls & NTP ---

    def _set_lead_ms(self, ms: int) -> None:
        self.lead_ms.set(ms)
        self.lead_scale.set(ms)
        self.lead_label_var.set(f"-{ms} ms")
        if self.adb_armed.get():
            self._arm_precision_trigger()

    def _on_scale_change(self, val: str) -> None:
        ms = int(round(float(val) / 25.0) * 25)
        self.lead_ms.set(ms)
        self.lead_label_var.set(f"-{ms} ms")
        if self.adb_armed.get():
            self._arm_precision_trigger()

    def _play_beep(self, freq: int, duration_ms: int) -> None:
        if not self.sound_enabled.get() or winsound is None:
            return
        threading.Thread(
            target=winsound.Beep,
            args=(freq, duration_ms),
            daemon=True,
        ).start()

    def start_ntp_sync(self) -> None:
        self.sync_btn.configure(state="disabled")
        self.ntp_status_var.set("Synchronisiere mit NTP-Atomuhr …")
        self.ntp_status_lbl.configure(fg="#f5c542")

        def worker() -> None:
            try:
                offset, delay, server = sync_ntp_best()
                mono_now = time.perf_counter()
                wall_now = time.time()
                with self.lock:
                    self.anchor_mono = mono_now
                    self.anchor_utc = wall_now + offset
                    self.ntp_synced = True
                    self.ntp_offset_ms = offset * 1000.0
                    self.ntp_delay_ms = delay * 1000.0
                    self.ntp_server = server
                sign = "+" if self.ntp_offset_ms >= 0 else "-"
                abs_ms = abs(self.ntp_offset_ms)
                off_str = (
                    f"{sign}{abs_ms / 1000.0:.2f} s"
                    if abs_ms >= 1000.0
                    else f"{sign}{abs_ms:.1f} ms"
                )
                msg = (
                    f"NTP OK ({server}) | PC-Uhr-Abweichung: {off_str} "
                    f"| RTT: {self.ntp_delay_ms:.1f} ms"
                )
                self.root.after(0, lambda: self._finish_sync(msg, "#38d996"))
            except Exception as exc:
                self.root.after(
                    0,
                    lambda: self._finish_sync(
                        f"NTP-Fehler (nutze PC-Uhr): {exc}", "#ff6b6b"
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _finish_sync(self, msg: str, color: str) -> None:
        self.ntp_status_var.set(msg)
        self.ntp_status_lbl.configure(fg=color)
        self.sync_btn.configure(state="normal")
        if self.adb_armed.get():
            self._arm_precision_trigger()

    def toggle_test_mode(self) -> None:
        if self.test_target_utc is None:
            self.test_target_utc = self.now_utc() + 10.0
            self.test_go_time_mono = None
            self.last_beep_second = None
            self.go_triggered_for_target = None
            self.test_btn.configure(text="Test abbrechen", bg="#d9534f")
            if self.adb_armed.get():
                self._arm_precision_trigger()
                self.reaction_var.set(
                    "Test läuft (10 s) mit SCHARFEM ADB-Tap! Bei 0.000 wird einmalig auf die Koordinaten getippt."
                )
            else:
                self.reaction_var.set(
                    "Test läuft (10 s) – drücke [Leertaste] beim grünen Signal (oder schalte ADB-Tap scharf)."
                )
        else:
            self._stop_test_mode()

    def _stop_test_mode(self) -> None:
        self.test_target_utc = None
        self.test_go_time_mono = None
        self.last_beep_second = None
        self.test_btn.configure(text="10-Sekunden-Test starten", bg="#4f8cff")
        if self.adb_armed.get():
            self._arm_precision_trigger()

    def _on_space_press(self, _event: tk.Event) -> None:
        if self.test_go_time_mono is None:
            return
        reaction_ms = (time.perf_counter() - self.test_go_time_mono) * 1000.0
        if 0 <= reaction_ms <= 3000:
            suggested = int(round((reaction_ms + 150) / 25.0) * 25)
            self.reaction_var.set(
                f"Manuelle Reaktionszeit: {reaction_ms:.0f} ms "
                f"(für manuelles Tippen ca. -{suggested} ms; für ADB reicht meist -200 bis -350 ms)."
            )
            self.test_go_time_mono = None

    def _next_beijing_midnight_utc(self, now_utc_ts: float) -> float:
        beijing_now = datetime.fromtimestamp(now_utc_ts, tz=BEIJING_TZ)
        next_midnight = (beijing_now + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return next_midnight.timestamp()

    def _set_panel_colors(self, bg: str, fg: str, sub_fg: str) -> None:
        self.countdown_panel.configure(bg=bg)
        self.mode_lbl.configure(bg=bg, fg=sub_fg)
        self.countdown_lbl.configure(bg=bg, fg=fg)
        self.target_detail_lbl.configure(bg=bg, fg=sub_fg)

    def _tick(self) -> None:
        now_ts = self.now_utc()
        mono_now = time.perf_counter()

        beijing_dt = datetime.fromtimestamp(now_ts, tz=BEIJING_TZ)
        local_dt = datetime.fromtimestamp(now_ts).astimezone()
        tz_name = local_dt.tzname() or "Lokal"
        self.local_tz_title.set(f"LOKALE ZEIT ({tz_name})")
        self.beijing_time_var.set(
            beijing_dt.strftime("%H:%M:%S.") + f"{beijing_dt.microsecond // 1000:03d}"
        )
        self.local_time_var.set(
            local_dt.strftime("%H:%M:%S.") + f"{local_dt.microsecond // 1000:03d}"
        )

        lead_sec = self.lead_ms.get() / 1000.0
        if self.test_target_utc is not None:
            raw_target = self.test_target_utc
            trigger_target = raw_target
            self.mode_var.set(
                "TEST-MODUS (ADB SCHARF!)" if self.adb_armed.get() else "TEST-MODUS (10-SEKUNDEN-ÜBUNG)"
            )
            self.target_detail_var.set(
                f"Ziel-Tap: ({self.tap_x_var.get()}, {self.tap_y_var.get()}) auf {self.selected_device.get() or '—'}"
            )
        else:
            raw_target = self._next_beijing_midnight_utc(now_ts)
            trigger_target = raw_target - lead_sec
            target_local_dt = datetime.fromtimestamp(trigger_target).astimezone()
            raw_local_dt = datetime.fromtimestamp(raw_target).astimezone()
            armed_tag = " [ADB SCHARF]" if self.adb_armed.get() else ""
            self.mode_var.set(f"COUNTDOWN BIS TIPP-ZEITPUNKT{armed_tag}")
            self.target_detail_var.set(
                f"Reset: {raw_local_dt.strftime('%H:%M:%S')} {tz_name} (00:00:00 Peking)  |  "
                f"Trigger: {target_local_dt.strftime('%H:%M:%S.')}"
                f"{target_local_dt.microsecond // 1000:03d}"
            )

            remaining_real = trigger_target - now_ts
            if (
                115.0 <= remaining_real <= 120.0
                and self.auto_resynced_for_target != raw_target
            ):
                self.auto_resynced_for_target = raw_target
                self.start_ntp_sync()

        remaining = trigger_target - now_ts

        if remaining <= 0.0 and self.go_triggered_for_target != trigger_target:
            self.go_triggered_for_target = trigger_target
            if not self.adb_armed.get():
                self.last_flash_text = "JETZT TIPPEN!"
            self.flash_until_mono = mono_now + 2.5
            self._play_beep(1760, 260)
            if self.test_target_utc is not None:
                self.test_go_time_mono = mono_now
                self._stop_test_mode()

        if mono_now < self.flash_until_mono:
            self.countdown_var.set(self.last_flash_text)
            self._set_panel_colors("#19a974", "#ffffff", "#e6fff5")
        else:
            rem = max(0.0, remaining)
            total_ms = int(rem * 1000)
            hours, rem_ms = divmod(total_ms, 3_600_000)
            minutes, rem_ms = divmod(rem_ms, 60_000)
            seconds, ms = divmod(rem_ms, 1000)
            self.countdown_var.set(f"{hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}")

            if 0.0 < rem <= 5.0:
                sec_ceil = int(rem) + 1
                if sec_ceil <= 5 and sec_ceil != self.last_beep_second:
                    self.last_beep_second = sec_ceil
                    self._play_beep(880, 75)
            elif rem > 6.0:
                self.last_beep_second = None

            if rem <= 3.0:
                self._set_panel_colors("#4a1b24", "#ff6b6b", "#ffb3b3")
            elif rem <= 10.0:
                self._set_panel_colors("#3d3118", "#ffd166", "#ffe8a3")
            else:
                self._set_panel_colors("#1c202a", "#eef1f7", "#94a0b8")

        self.root.after(16, self._tick)

    def _on_close(self) -> None:
        self._cancel_precision_trigger()
        self._close_adb_shell()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    TimingHelperApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
