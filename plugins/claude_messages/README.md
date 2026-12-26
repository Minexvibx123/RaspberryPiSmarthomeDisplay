# Claude Nachrichten

Zeigt Nachrichten groß über jeder Ansicht, weckt das Display und schickt die Antwort zurück.

**Senden** – in Home Assistant eine Benachrichtigung anlegen, deren ID mit `claude_` beginnt:

```yaml
action: persistent_notification.create
data:
  notification_id: claude_waesche
  title: Wäsche
  message: "Die Maschine ist fertig. Trockner starten? [[Ja|Nein|Später]]"
```

`[[…]]` am Ende legt bis zu vier Antwortknöpfe fest, ohne Angabe gibt es „OK“.

**Antwort** – steht danach in `input_text.claude_antwort` als `<id>|<Antwort>|<Zeit>`.
Der Helfer muss in Home Assistant existieren (Text, maximal 255 Zeichen).

**Nachtruhe** – zwischen 22 und 7 Uhr weckt eine Nachricht das ausgeschaltete Display nicht.
Sie erscheint, sobald es jemand antippt. Die Zeiten stehen in den Plugin-Einstellungen,
gleiche Stunden schalten die Nachtruhe ab.

Der Verlauf liegt in `data/claude_messages.json` (letzte 50 Nachrichten).
