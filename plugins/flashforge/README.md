# Plugin: flashforge

Integration für Flashforge-3D-Drucker (z. B. Adventurer 5M Pro) über das
dokumentierte TCP-Protokoll (Port `8899`).

## App „3D-Drucker“

- Kamerabild, Fortschritt, Schicht, geschätzte Restzeit, Düsen- und Betttemperatur
- Pause, Fortsetzen und Abbrechen (mit Rückfrage)
- Achsen bewegen, nur wenn kein Druck läuft; Z höchstens 10 mm auf einmal
- Steckdose aus Home Assistant schalten. Die App sperrt das Ausschalten während
  eines Drucks. Andere Apps und Home Assistant selbst sind davon nicht betroffen.
- Benachrichtigung auf dem Panel, wenn ein Druck fertig ist

## Funktionen

- **Printer Status** – Maschinenstatus, Fortschritt, Düsen- und Betttemperatur
  (G-Code `M119`, `M27`, `M105`).
- **Print Control** – Pause (`M25`), Fortsetzen (`M24`), Abbrechen (`M26`,
  mit Bestätigung).
- **Drucker-Kamera** – MJPEG-Livestream (Standard: Port `8080`,
  Pfad `/?action=stream`). Der Stream wird nur gestartet, solange das Widget
  sichtbar ist (`showEvent`/`hideEvent`) und bei Widget-Löschung sauber
  beendet.

## Widgets

| type_name | Anzeigename | Beschreibung |
|---|---|---|
| `printer_status` | Drucker-Status | Live-Status-Temperatur/Fortschritt |
| `printer_control` | Drucker-Steuerung | Pause/Fortsetzen/Abbrechen |
| `flashforge_camera` | Drucker-Kamera | MJPEG-Livestream (Properties: `host`, `stream_port`, `stream_path`) |

## API

`plugins/flashforge/api.py` – dokumentierter Roh-TCP-Client:

- `command(command)` – einzelner G-Code.
- `move(dx, dy, dz, feed_rate)` – relative Achsbewegung.
- `home()` – `G28`.
- `status()` – Dict mit `status`, `progress`, `nozzle`, `bed`.
- `pause()/resume()/cancel()`.

Kontext-Handshake pro Batch: `~M601 S1` (Control übernehmen) … `~M602`
(Control freigeben). Alle Kommandos nutzen `~`-Präfix und werden auf
`\r\n` terminiert; Antworten werden bis `ok` gelesen.

## Einstellungen

Plugins-Tab: `host` (Drucker-IP), `port` (TCP-Steuerport, Standard `8899`),
`power_switch` (Steckdose; leer = Schalter mit „Adventurer“ oder „Flashforge“ im Namen).

## Fehlertoleranz

- Kein erreichbarer Drucker → Widgets zeigen einen Fehlerhinweis, die App
  bleibt stabil.
- Kamera: Lese-Thread meldet `offline`, wenn der Stream nicht erreichbar ist,
  und versucht es nach 2 s erneut.