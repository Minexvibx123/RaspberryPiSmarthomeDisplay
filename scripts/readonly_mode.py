"""Sperrt alles, was ausserhalb der App etwas veraendert (fuer Test- und Bildskripte).

Lesen bleibt moeglich: Zustaende kommen weiter von Home Assistant. Dienstaufrufe,
Panel-Automationen, HTTP-Schreibzugriffe und Systembefehle werden nur protokolliert.
"""
from __future__ import annotations

import subprocess

import requests

blocked: list[str] = []
_run = subprocess.run
_READING = {"ping", "ip", "docker", "systemctl", "getent"}


def activate() -> None:
    from app.core.homeassistant import HomeAssistantClient
    from app.core.workflows import WorkflowEngine

    def call_service(self, domain, service, entity_id=None, **data) -> None:
        blocked.append(f"{domain}.{service} {entity_id or ''}")

    def refuse(url, *_args, **_kwargs):
        blocked.append(f"HTTP {url}")
        raise requests.RequestException("im Testmodus gesperrt")

    def run(command, *args, **kwargs):
        words = command if isinstance(command, (list, tuple)) else [str(command)]
        changing = words[0] == "docker" and words[1] not in ("ps", "stats", "logs")
        changing = changing or (words[0] == "systemctl" and words[1] != "is-active")
        if words[0] not in _READING or changing:
            blocked.append("Befehl " + " ".join(map(str, words)))
            raise OSError("im Testmodus gesperrt")
        return _run(command, *args, **kwargs)

    HomeAssistantClient.call_service = call_service
    WorkflowEngine._run = lambda self, steps: blocked.append("Automation")
    requests.post = requests.put = requests.delete = refuse
    subprocess.run = run
