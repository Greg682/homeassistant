#!/usr/bin/env python3
"""
Ponte leggero locale tra Amazon Alexa Custom Skill (via Tailscale Funnel)
e Home Assistant (/api/alexa con Bearer Token).
Ascolta solo su 127.0.0.1:8124.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8124
HA_ALEXA_URL = "http://127.0.0.1:8123/api/alexa"
ENV_FILE = "/opt/homeassistant/alexa_bridge.env"


def load_env(path):
    cfg = {}
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


def build_speech(text, should_end_session=True, reprompt=None):
    resp = {
        "version": "1.0",
        "response": {
            "outputSpeech": {
                "type": "PlainText",
                "text": text,
            },
            "shouldEndSession": should_end_session,
        },
    }
    if reprompt:
        resp["response"]["reprompt"] = {
            "outputSpeech": {
                "type": "PlainText",
                "text": reprompt,
            }
        }
    return resp


def clean_empty_slots(event):
    req = event.get("request", {})
    intent = req.get("intent", {})
    slots = intent.get("slots")
    if isinstance(slots, dict):
        intent["slots"] = {
            k: v
            for k, v in slots.items()
            if isinstance(v, dict) and v.get("value") not in (None, "")
        }
    return event


def handle_alexa_event(event, ha_token):
    req_type = event.get("request", {}).get("type", "")

    if req_type == "LaunchRequest":
        return build_speech(
            "Dimmi cosa vuoi fare con la wallbox. Puoi avviare la ricarica, impostare gli ampere o programmare un orario.",
            should_end_session=False,
            reprompt="Puoi dire ad esempio: avvia la ricarica a 16 ampere, oppure programma avvio ricarica alle 9 e 00.",
        )

    if req_type == "SessionEndedRequest":
        return {"version": "1.0", "response": {"shouldEndSession": True}}

    if req_type == "IntentRequest":
        intent_name = event.get("request", {}).get("intent", {}).get("name", "")

        if intent_name == "AMAZON.HelpIntent":
            return build_speech(
                "Puoi dire: avvia la ricarica, avvia la ricarica a 16 ampere, imposta la corrente a 18 ampere, programma avvio ricarica alle 9 e 00 a 16 ampere, oppure arresta la ricarica.",
                should_end_session=False,
            )

        if intent_name in ("AMAZON.CancelIntent", "AMAZON.StopIntent"):
            return build_speech("Va bene, a presto.", should_end_session=True)

        if intent_name == "AMAZON.FallbackIntent":
            return build_speech(
                "Non ho capito il comando. Riprova dicendo ad esempio: avvia la ricarica a 16 ampere.",
                should_end_session=False,
            )

        payload = json.dumps(clean_empty_slots(event)).encode("utf-8")
        req = urllib.request.Request(
            HA_ALEXA_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {ha_token}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            sys.stderr.write(f"[alexa_bridge] HA HTTP error {e.code}\n")
            return build_speech(
                f"Home Assistant ha risposto con errore {e.code}. Verifica il token."
            )
        except Exception as e:
            sys.stderr.write(f"[alexa_bridge] HA error: {e}\n")
            return build_speech(
                "Non riesco a raggiungere Home Assistant in questo momento."
            )

    return build_speech("Comando non supportato.")


class AlexaBridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        sys.stdout.write(f"[alexa_bridge] {format % args}\n")
        sys.stdout.flush()

    def _send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send_json(405, {"error": "Method Not Allowed"})

    def do_POST(self):
        cfg = load_env(ENV_FILE)
        ha_token = cfg.get("HA_TOKEN") or os.environ.get("HA_TOKEN", "")
        allowed_skill = cfg.get("SKILL_ID") or os.environ.get("SKILL_ID", "")

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            event = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "Invalid JSON"})
            return

        if allowed_skill:
            app_id = (
                event.get("session", {}).get("application", {}).get("applicationId")
                or event.get("context", {})
                .get("System", {})
                .get("application", {})
                .get("applicationId")
                or ""
            )
            if app_id != allowed_skill:
                self._send_json(403, {"error": "Forbidden Skill ID"})
                return

        if not ha_token:
            self._send_json(
                200,
                build_speech("Token di Home Assistant non configurato sul server."),
            )
            return

        result = handle_alexa_event(event, ha_token)
        self._send_json(200, result)


if __name__ == "__main__":
    server = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), AlexaBridgeHandler)
    sys.stdout.write(
        f"[alexa_bridge] In ascolto su http://{LISTEN_HOST}:{LISTEN_PORT}\n"
    )
    sys.stdout.flush()
    server.serve_forever()
