# Beijing 00:00 Timing-Helper (+ ADB Auto-Tap)

Ein leichtgewichtiges Windows-Desktop-Tool (Python ohne externe Pakete), das sich direkt per **NTP** mit Atomuhren synchronisiert, exakt bis **00:00:00 Uhr Pekinger Zeit (UTC+8)** herunterzählt und optional per **ADB (USB oder WLAN)** im eingestellten Moment exakt einmal auf einen Button (z. B. *„Anfrage zur Freischaltung“* in der Xiaomi Community App) tippt.

---

## Features

- **Echte NTP-Zeitsynchronisation** (`ptbtime1.ptb.de`, `ptbtime2.ptb.de`, `time.google.com`, `pool.ntp.org`) – funktioniert unabhängig von einer verstellten Windows- oder Smartphone-Uhr und misst Abweichung sowie Round-Trip-Latenz (RTT).
- **Automatischer Re-Sync** 2 Minuten vor dem Zielzeitpunkt.
- **Winter-/Sommerzeit-sicher:** Zeigt live **Peking (UTC+8)** und deine **lokale Zeit** auf die Millisekunde genau:
  - Winterzeit (**MEZ / UTC+1**): `00:00:00 Peking` = **`17:00:00 Uhr`**
  - Sommerzeit (**MESZ / UTC+2**): `00:00:00 Peking` = **`18:00:00 Uhr`**
- **Einstellbarer Vorlauf (ms):** Kompensiert Netzlatenz (und beim manuellen Tippen die menschliche Reaktionszeit).
- **Visueller & akustischer Countdown:** Pieptöne bei `5 – 4 – 3 – 2 – 1` und grünes Signal + hoher Ton bei `0.000`.
- **10-Sekunden-Testmodus:** Zum gefahrlosen Testen (inkl. Reaktionszeit-Messung per `Leertaste`).
- **ADB Auto-Tap (USB & WLAN):**
  - Automatische Erkennung der Button-Koordinaten (`com.mi.global.bbs:id/btnApply` / *„Anfrage zur Freischaltung“*) per `uiautomator dump`.
  - Ein-Klick-Umschaltung von **USB auf WLAN-ADB (`tcpip 5555`)** sowie direkte Verbindung per `IP:Port`.
  - **Vorgewärmte `adb shell`-Pipe** + eigener High-Precision-Trigger-Thread für minimalen Dispatch-Jitter.
  - Automatischer Check der HyperOS-Berechtigung `persist.security.adbinput`.

---

## Voraussetzungen

1. **Windows** mit installiertem **Python 3** (inkl. Standardbibliothek `tkinter` und `winsound` – keine `pip`-Pakete nötig).
2. *(Nur für ADB Auto-Tap)* **Android Platform Tools (`adb.exe`)** installiert (z. B. per `winget install Google.PlatformTools`).
3. *(Auf dem Xiaomi-/POCO-Smartphone)* In den **Entwickleroptionen** aktivieren:
   - **USB-Debugging**
   - **USB-Debugging (Sicherheitseinstellungen)** *(zwingend unter HyperOS, sonst blockiert Android `adb shell input tap`)*
   - *(Optional für kabelloses Debugging ohne USB)* **Kabelloses Debugging**

---

## Schnellstart

1. Starte das Tool per Doppelklick auf **`start_timer.bat`** (oder im Terminal mit `python beijing_timer.py`).
2. Prüfe oben in der Statuszeile, dass **`NTP OK`** grün angezeigt wird.

### Variante A: Manuelles Tippen (ohne ADB)

1. Stelle den **Vorlauf** auf ca. **`-500 ms`** bis **`-700 ms`** (Reaktionszeit + Netzlatenz).
2. Nutze **„10-Sekunden-Test starten“** und drücke beim grünen Signal die **`Leertaste`**, um deine persönliche Reaktionszeit zu messen.
3. Öffne kurz vor `17:00 Uhr MEZ` (bzw. `18:00 Uhr MESZ`) auf dem Handy die Xiaomi Community App bis zum Button und tippe beim grünen **`JETZT TIPPEN!`**-Signal.

### Variante B: Präziser Einzel-Tap per ADB (USB oder WLAN)

1. **Per USB verbinden** (stabilster Jitter) und auf **„Aktualisieren“** klicken – das Gerät erscheint in der Liste und die Statuszeile sollte `USB-Debugging (Sicherheit): AKTIV` anzeigen.
   - **Optional auf WLAN wechseln:** Klicke auf **„USB -> WLAN (Port 5555)“**. Sobald `connected` erscheint, kannst du das USB-Kabel abziehen und oben das `IP:5555`-Gerät auswählen.
   - **Direkt über kabelloses Debugging:** Gib die am Handy angezeigte `IP:Port` im Feld *WLAN-ADB* ein und klicke auf **„Verbinden“**.
2. Öffne auf dem Smartphone die **Xiaomi Community App → Ich → Bootloader entsperren**, sodass der Button **„Anfrage zur Freischaltung“** sichtbar ist.
3. Klicke im Tool auf **„Button automatisch erkennen“** – die exakten `X / Y`-Koordinaten werden ausgelesen und übernommen *(Standard voreingestellt für POCO F8 Ultra `1200×2608`: `600, 2414`)*.
4. Stelle den **Vorlauf** für ADB auf ca. **`-200 ms` bis `-350 ms`** (da keine menschliche Reaktionszeit anfällt).
5. **Display am Handy wach lassen** und den Haken bei **„ADB Auto-Tap SCHARF SCHALTEN“** setzen.
6. Bei `0.000` löst das Tool einmalig `input tap X Y` aus und entschärft sich anschließend automatisch.

---

## Ablauf kurz vor 17:00 Uhr MEZ (Checkliste)

- [ ] Mi-Konto ist mindestens **30 Tage** alt und in der Xiaomi Community App auf Region **Global** eingestellt.
- [ ] `start_timer.bat` ca. 5 Minuten vorher gestartet, **NTP OK** grün.
- [ ] Handy verbunden (USB oder WLAN), `USB-Debugging (Sicherheit): AKTIV`.
- [ ] In der Xiaomi Community App auf der Seite **Bootloader entsperren**, Display bleibt an.
- [ ] Button-Koordinaten geprüft (**„Button automatisch erkennen“**).
- [ ] **„ADB Auto-Tap SCHARF SCHALTEN“** aktiviert.

---

## Fehlerbehebung

- **`USB-Debugging (Sicherheitseinstellungen) ist AUS`:** In den Entwickleroptionen von HyperOS aktivieren (erfordert angemeldetes Mi-Konto + eingelegte SIM-Karte).
- **`adb.exe nicht gefunden`:** Android Platform Tools installieren (`winget install Google.PlatformTools`) und Tool neu starten.
- **Button nicht erkannt:** Sicherstellen, dass die Xiaomi Community App im Vordergrund auf der Seite *„Bootloader entsperren“* geöffnet und der Bildschirm entsperrt ist.
- **PC-Uhr weicht stark ab:** Kein Problem für das Tool – es rechnet intern rein mit der NTP-Atomuhrzeit. Die Windows-Uhr sollte trotzdem gelegentlich in den Windows-Einstellungen neu synchronisiert werden.

---

## Dateien im Repository

| Datei | Beschreibung |
| --- | --- |
| `beijing_timer.py` | Hauptanwendung (Tkinter-GUI, SNTP-Client, High-Precision-Trigger, ADB-Steuerung) |
| `start_timer.bat` | Windows-Starter ohne Konsolenfenster (`pythonw.exe`) |
| `README.md` | Anleitung & Checkliste |
| `.gitignore` | Ignoriert Python-Cache- und temporäre Dateien |
