# HomePanel – Visual Home Assistant Touchpanel

Ein natives, hochgradig anpassbares Touchpanel für Home Assistant, gebaut für
Raspberry Pi 5 + 7"-Touchdisplay. Der Fokus liegt auf **visueller
Anpassbarkeit ohne YAML/JSON/Code** – Elemente werden per Tippen, Ziehen und
Skalieren direkt auf dem Bildschirm bearbeitet.

## Dokumentation

Ausführliche Referenzdokumentation für Entwickler und Betreiber liegt im
Verzeichnis [`docs/`](docs/README.md):

- [Architektur](docs/architecture.md)
- [Core-Layer (Datenbank, HA-Client, State-Manager, …)](docs/core.md)
- [UI-Layer (Editor, Dashboard, Themes, …)](docs/ui.md)
- [Widget-System & Widget-Referenz](docs/widgets.md)
- [Plugin-Entwicklung](docs/plugin-development.md) & [Plugin-Katalog](docs/plugins/README.md)
- [Deployment / systemd](docs/deployment.md)
- [Skripte](docs/scripts.md)

## Features

- Neues Design-System (`app/ui/design.py`): Palette + Stylesheet für alle Qt-Widgets,
  automatische Kontrastprüfung (keine helle Schrift auf hellem Grund), Live-Wisch-
  Übergang mit Parallax und Schatten.
- 30 eingebaute Apps (Rechner, Timer, Notizen, Wetter, Nachrichten, Spiele,
  Energie-/Batterie-/Sicherheitsübersicht u. a.) plus App-Store mit Katalog.
- Apps aus fremden GitHub-Repositories installierbar (nur `https://github.com`,
  installiert deaktiviert, nie automatisch ausgeführt).
- Verbindung zu Home Assistant über REST + WebSocket (Live-Updates, Auto-Reconnect)
- Demo-Modus mit simulierten Entities (kein Home Assistant nötig zum Testen)
- Visueller Editor: Drag & Drop, Skalieren, Eigenschaftenpanel, Ebenen (z-Index),
  Duplizieren, Löschen, Rückgängig/Wiederholen, Raster/Snap
- Editor: Copy/Paste (Ctrl+C/V), Multi-Select (Shift+Click), bedingte Sichtbarkeit
- Buttons können mehrere Home-Assistant-Service-Aktionen nacheinander ausführen;
  Service-Aufrufe blockieren die Oberfläche nicht; Aktionsketten lassen sich
  als Vorlagen speichern und in weiteren Buttons wiederverwenden.
- Element-Bibliothek (44 Kern-Widget-Typen, Plugins registrieren weitere zur Laufzeit):
  - Steuerung: Button, Licht, Schalter, Slider, Thermostat, Rollladen, Medienplayer, Timer, Lüfter, Schloss, Luftbefeuchter, Alarmanlage, Saugroboter, Szenen-Grid, Zahlenwert, Auswahlliste
  - Anzeige: Sensor, Wetter (Home Assistant), Wetter (Open-Meteo, ohne API-Key), Uhr, Text, Icon, Entity-Liste, Kamera, Sensor-Verlauf, Kalender, To-Do-Liste, Person, Container, Benachrichtigungen, Energie und HA-Energiedashboard
  - Internet: Kryptokurs, Aktienkurs, Wechselkurs, Zitat, Witz, Feiertag, Internet-Status, News-Feed
  - System: System-Monitor, Konsole
  - Apps: Web-Panel (optional, QtWebEngine mit sicherem Fallback ohne Absturz)
  - Custom: Eigenes Widget (siehe „Custom Widget Builder“ unten)
- Animation Engine: kurze, performante Fade/Slide/Pulse/Bounce/Shake/Glow-Effekte bei Eintritt und Zustandswechsel, konfigurierbar pro Widget
- Bedingtes Styling: Hintergrund-/Textfarbe abhängig von Entity-Zustand ändern (equals/not_equals/greater_than/less_than/contains/online/offline/true/false)
- Custom Widget Builder: eigene Widgets aus Text/Icon/Sensor-Wert/Fortschrittsbalken/Button zusammenstellen, ohne Python – sichere Textvorlagen wie `{{ state | round(1) }}`
- Workflow-Editor: Entity-Zustand als Auslöser, geordnete Home-Assistant-Aktionen und Wartezeiten, mit Aktivieren/Deaktivieren und SQLite-Speicherung
- Bedingte Sichtbarkeit: Widgets nur bei bestimmtem Entity-Zustand anzeigen (oder invertiert)
- Hintergrundbilder und Farbverläufe (vertikal/horizontal/radial) pro Widget; eigene Hintergrundbilder pro Seite und eigene Bilder als Icons (Datei-Auswahl direkt im Editor)
- COMMON_SCHEMA: Schriftart, Icon-Position, Innenabstand für jedes Widget
- Auto Dark/Light Mode (nach Tageszeit: 7:00–19:00 hell, sonst dunkel)
- Zweistufiger Standby nach Inaktivität: Abdunkeln nach 2 Min., Display aus nach 5 Min. (Zeiten und Abdunkel-Stärke in den Einstellungen; Aufwecken per Berührung)
- Screensaver-Modus wählbar: digitale Uhr oder Systeminformationen (CPU/RAM/Temperatur), optional mit eigenem Hintergrundbild
- Raum-basierte Entity-Auswahl (keine manuelle Entity-ID nötig)
- Themes (Aurora, Porcelain, Minimal, Dark Glass, Industrial, Modern) + Light/Dark/Auto
- Icon-Packs: HomePanel Line, Font Awesome 6, Material Design Icons, Phosphor und Remix
- Beliebig viele Seiten mit Bottom-Navigation oder Seitenleiste; Seiten im Editor löschen (mit Bestätigung, Schutz für die letzte Seite)
- Im Dashboard horizontal wischen: links/rechts zur Nachbarseite mit animiertem Slide-Übergang; im Editor deaktiviert
- Responsive Layout (skaliert auf jede Auflösung/Orientierung)
- SQLite-Speicherung aller Seiten/Widgets/Themes/Vorlagen/Workflows/Einstellungen
- Backup, Export/Import der Konfiguration über die UI (Geheimnisse wie Tokens/Sessions/Passwörter werden beim Export automatisch ausgeschlossen)
- Einrichtungsassistent beim ersten Start
- Editor-Modus per 3-Sekunden-Langdruck auf die obere linke Ecke, optional PIN-geschützt
- Raspberry-Pi-5-Kiosk-Betrieb mit cage, Touch-Rotation und optionaler Browser-Ansicht per noVNC
- Lokaler App-Store mit Installieren/Entfernen gebündelter Apps: Energie, Musik und Geräte
- Plugin-System mit grafischer Verwaltung (aktivieren/deaktivieren/neu laden, Fehler werden isoliert angezeigt statt die App abstürzen zu lassen); mitgelieferte Plugins:
  - **System-Monitoring**: CPU/RAM/Speicher/Netzwerk sowie systemd-Dienste (Start/Stop/Neustart mit Bestätigung)
  - **Flashforge**: Live-Status/-Steuerung für Flashforge-3D-Drucker über das dokumentierte TCP-Protokoll (Port 8899) sowie eine **Drucker-Kamera** (MJPEG-Livestream, wird nur bei sichtbarem Widget gestartet)
  - **Pi-hole**: Statistiken und zeitlich begrenztes Deaktivieren der Blockierung über die Pi-hole-v6-API
  - **Netzwerk**: Erreichbarkeit einzelner Geräte per Ping und manuelle Suche aktiver Hosts im privaten LAN (maximal `/24`, ohne Portscan)
  - **Docker**: Container-Liste, Start/Stop/Neustart (lokaler Docker-Socket)
  - **Browser**: interner Touch-Browser (optional, QtWebEngine) mit Bookmarks, öffnet sich innerhalb von HomePanel über den App-Launcher
  - **Energie, Musik, Geräte**: eigenständige Touch-Apps für Energiedaten, HA-Mediaplayer und Entity-Übersicht
- systemd-Service + Kiosk-Skript für Autostart auf dem Pi

## Projektstruktur

```
app/
├── main.py                  Einstiegspunkt
├── core/
│   ├── homeassistant.py     REST-Client
│   ├── websocket.py         WebSocket-Client mit Auto-Reconnect
│   ├── database.py          SQLite-Zugriff (Seiten/Widgets/Themes/Vorlagen/Workflows/Settings)
│   ├── state_manager.py     Zentrale Entity-Zustände + Demo-Modus
│   ├── settings.py          Typisierte Settings-Wrapper
│   ├── service_registry.py  Zentrale Service-Registry für Plugins
│   ├── animations.py        Zentrale Animation Engine (Fade/Slide/Pulse/Bounce/Shake/Glow)
│   ├── conditions.py        Sichere Bedingungsauswertung (Sichtbarkeit + Styling)
│   ├── expressions.py       Sicheres Whitelist-Template-System (kein eval/exec)
│   └── workflows.py         Listenbasierte WENN/DANN/WARTEN-Workflow-Engine
├── plugins/
│   ├── api.py, discovery.py, manager.py, plugin_settings.py   Plugin-Kern
│   └── ...                  siehe plugins/ im Projektwurzelverzeichnis
├── ui/
│   ├── main_window.py        App-Shell, Editor-Gesten, Routing, Standby/Screensaver
│   ├── dashboard.py           Canvas-Rendering (normal + Editor)
│   ├── editor.py               Editor-Werkzeugleiste, Undo/Redo, Vorlagen, Speichern/Abbrechen
│   ├── properties.py            Dynamisches Eigenschaftenpanel (inkl. Builder-Aktionen)
│   ├── custom_widget_builder.py  Dialog zum Zusammenstellen eigener Widgets
│   ├── service_actions.py       Editor für geordnete HA-Service-Aktionen
│   ├── app_store.py             Lokaler Store für gebündelte Plugin-Apps
│   ├── workflow_editor.py       Verwaltung von Triggern, Aktionen und Wartezeiten
│   ├── app_launcher.py           Touch-Launcher für Plugin-Apps (z. B. Browser)
│   ├── element_library.py        Widget-Bibliothek + Entity-Picker
│   ├── navigation.py              Bottom-/Sidebar-Navigation
│   ├── themes.py                   Theme-Presets + Stylesheet-Generator + Theme-Editor
│   ├── setup_wizard.py              Ersteinrichtung
│   └── settings_screen.py            Einstellungen (Verbindung, Design, Standby, Plugins, Backup)
└── widgets/
    ├── base.py               Basisklasse + Property-Schema-System (inkl. Animation/Styling-Felder)
    ├── button.py, light.py, switch.py, sensor.py, thermostat.py,
    │   slider.py, cover.py, weather.py, weather_api.py, clock.py, text.py,
    │   icon_widget.py, entity_list.py, console.py, energy.py,
    │   energy_dashboard.py, web.py
    ├── custom_widget.py      Eigenes Widget (Custom Widget Builder Rendering)
    └── registry.py           Widget-Typ-Registry (Plugin-Seam)

plugins/                      Echte Integrationen, siehe Feature-Liste oben
├── example_plugin/
├── system_monitor/
├── flashforge/
├── pihole/
├── network/
├── docker/
└── browser/

docs/                         Ausführliche Dokumentation (Architektur, Core,
                              UI, Widgets, Plugin-Entwicklung, Deployment)

scripts/                      Installations-, Kiosk-, Aktualisierungs-, Diagnose-
                              und Verifikations-Skripte (siehe docs/scripts.md)

systemd/                      Units für Panel, Touch-Hilfe und Browser-VNC
```

## Entwicklung / Ausführen

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.main --windowed   # Fenster statt Fullscreen
python -m app.main --windowed --demo   # erzwingt Demo-Modus
```

Beim ersten Start öffnet sich der Einrichtungsassistent (Sprache, Home-Assistant-
Adresse + Token oder Demo-Modus). Danach startet das Panel direkt in den
Normalbetrieb.

## Editor-Modus aktivieren

Oben links 3 Sekunden gedrückt halten (optional durch PIN in den Einstellungen
geschützt). Im Editor: `+ Element` fügt ein Widget aus der Bibliothek hinzu,
Tippen wählt ein Widget aus (Eigenschaftenpanel rechts), der blaue Punkt an der
Ecke skaliert, Ziehen verschiebt. `Speichern` behält die Änderungen,
`Abbrechen` verwirft alles seit dem Öffnen des Editors.

## Autostart auf dem Raspberry Pi

Für eine neue Installation direkt aus GitHub auf dem Pi:

```bash
curl -fsSL https://raw.githubusercontent.com/Minexvibx123/RaspberryPiSmarthomeDisplay/main/scripts/install-github.sh | bash
```

Standardmäßig wird nach `~/homepanel` installiert. Ein bestehendes Panel wird
ohne Dateisynchronisation direkt aus GitHub aktualisiert:

```bash
~/homepanel/scripts/update-github.sh
```

Das Update prüft vor dem Start auf lokale Änderungen, verwendet ausschließlich
einen Git-Fast-Forward, aktualisiert die Python-Abhängigkeiten und startet den
laufenden HomePanel-Service anschließend wieder. Die lokale SQLite-Datenbank in
`data/` bleibt dabei unverändert.

Für eine lokale Entwicklungskopie bleibt das bisherige Setup verfügbar:

```bash
./scripts/install.sh
sudo systemctl start homepanel.service
```

Das Skript installiert alle Systempakete (Wayland-Kiosk-Stapel: `cage`,
`wlr-randr`, `xwayland`, dazu die Qt/PySide6-Laufzeitbibliotheken), legt ein
virtualenv an, installiert die Python-Abhängigkeiten und richtet einen
systemd-Service ein, der HomePanel im Kiosk-/Fullscreen-Modus startet.
Für den Standby-Modus (Display abschalten) installiert es zusätzlich eine
udev-Regel, die der Gruppe `video` Schreibrechte auf die Backlight-Sysfs-
Dateien gibt – der Benutzer muss dafür Mitglied der Gruppe `video` sein
(nach dem ersten Setup einmal neu anmelden).

## Architektur-Hinweise für Erweiterungen

- Neue Widgets: Klasse in `app/widgets/` mit `PROPERTY_SCHEMA` anlegen und in
  `app/widgets/registry.py` eintragen – Editor, Bibliothek und
  Eigenschaftenpanel benötigen keine Änderungen.
- Neue Themes: Presets in `app/ui/themes.py` (`BUILT_IN_THEMES`) ergänzen oder
  über die Einstellungen als benutzerdefiniertes Theme speichern.
- Mehrere Panels/zentrale Konfiguration: `Database.export_config()` /
  `import_config()` bilden bereits die Grundlage für Sync zwischen Geräten.

## Sicherheit

- Das Home-Assistant-Token wird ausschließlich lokal in SQLite gespeichert und
  nie geloggt.
- Editor und Einstellungen können optional per PIN geschützt werden.
- Es werden keine zusätzlichen Netzwerk-Ports geöffnet; die App verbindet sich
  ausgehend zu Home Assistant und optional zu Plugin-Endpunkten (Flashforge,
  Pi-hole, Docker-Socket, Netzwerkgeräte).
- Beim Konfigurations-Export werden Einstellungsschlüssel, die wie `token`,
  `sid`, `password`, `secret` oder `api_key` aussehen, automatisch ausgeschlossen
  (auch für Plugin-Einstellungen), sofern der Export nicht ausdrücklich
  Geheimnisse einschließen soll.

## Lizenz

MIT, siehe [LICENSE](LICENSE).

## Bedienung

| Geste | Wirkung |
| --- | --- |
| Statusleiste oben antippen oder herunterziehen | Schnelleinstellungen und Benachrichtigungen |
| Balken unten antippen | Startseite |
| Vom Balken nach oben wischen | Alle Apps |
| Benachrichtigung zur Seite wischen | Schließen, auch in Home Assistant |

Dauerhafte Benachrichtigungen aus Home Assistant (`persistent_notification`) erscheinen
automatisch als Banner und in der Leiste. Plugins nutzen dieselbe Stelle über
`services.resolve("notifications").post(id, titel, text)`.

Mit `"icon"` in der `manifest.json` bekommt eine Plugin-App ihr eigenes Symbol
(Namen siehe `ICON_NAMES` in `app/widgets/icons.py`).

### Apps

- **Räume**: Geräte nach den Bereichen aus Home Assistant, mit Dimmer, Rollladenhöhe, Thermostat und Musik
- **Heizung & Klima**: Drehrad für die Temperatur, Betriebsart und Gebläsestufe
- **Musik** (Plugin `media_center`): Cover, Favoriten, Lautstärke und Lautsprechergruppen; Mini-Player in der Schnellleiste
- **Energie** (Plugin `energy_app`): Energiefluss live und Langzeitstatistik. Die Sensoren werden erkannt und lassen sich zuordnen.
- **Wecker & Timer**: weckt mit Musik von einem Lautsprecher und schaltet das Display ein. Es klingelt nur das Display, nicht die Browser-Ansicht. Timer melden sich nur auf dem Bildschirm.
- **Listen**: eigene Listen und To-do-Listen aus Home Assistant
- **Haus-Check**: Warnungen, offene Türen, schwache Batterien, Ausfälle und Updates
- **3D-Drucker** (Plugin `flashforge`): Kamera, Fortschritt, Steuerung und Steckdose
- **Wetter**, **2048**, **Vier gewinnt**

Beim Antippen eines Textfelds öffnet sich eine deutsche Bildschirmtastatur. Im Browser hat sie eine eigene Taste.

### Oberfläche testen

Nur in einer Entwicklungskopie, nicht im laufenden Panel:

```bash
.venv/bin/python scripts/test-ui.py                  # Bedientest mit Touch-Ereignissen
.venv/bin/python scripts/render-ui.py /tmp/bilder    # Ansichten als PNG
```

Beide Skripte sperren Schaltbefehle (`scripts/readonly_mode.py`), im Haus passiert nichts.
