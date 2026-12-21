import json
import urllib.request
import urllib.error

# ==============================================================================
# INSERISCI QUI I TUOI DUE VALORI (URL Tailscale Funnel + Token Home Assistant)
# ==============================================================================
HA_ALEXA_URL = "https://homeserver.tail6e2be4.ts.net/api/alexa"
HA_TOKEN = "INSERISCI-QUI-IL-TUO-TOKEN-DI-LUNGA-DURATA"
# ==============================================================================


def build_speech(text, should_end_session=True, reprompt=None):
    resp = {
        "version": "1.0",
        "response": {
            "outputSpeech": {
                "type": "PlainText",
                "text": text
            },
            "shouldEndSession": should_end_session
        }
    }
    if reprompt:
        resp["response"]["reprompt"] = {
            "outputSpeech": {
                "type": "PlainText",
                "text": reprompt
            }
        }
    return resp


def clean_empty_slots(event):
    """Rimuove eventuali slot opzionali non pronunciati per evitare errori su HA."""
    req = event.get("request", {})
    intent = req.get("intent", {})
    slots = intent.get("slots")
    if isinstance(slots, dict):
        cleaned = {k: v for k, v in slots.items() if isinstance(v, dict) and v.get("value") not in (None, "")}
        intent["slots"] = cleaned
    return event


def lambda_handler(event, context):
    req_type = event.get("request", {}).get("type", "")

    if req_type == "LaunchRequest":
        return build_speech(
            "Dimmi cosa vuoi fare con la wallbox. Puoi avviare la ricarica, impostare gli ampere o programmare un orario.",
            should_end_session=False,
            reprompt="Puoi dire ad esempio: avvia la ricarica a 16 ampere, oppure programma avvio ricarica alle 9 e 00."
        )

    if req_type == "SessionEndedRequest":
        return build_speech("", should_end_session=True)

    if req_type == "IntentRequest":
        intent_name = event.get("request", {}).get("intent", {}).get("name", "")

        if intent_name == "AMAZON.HelpIntent":
            return build_speech(
                "Puoi dire: avvia la ricarica, avvia la ricarica a 16 ampere, imposta la corrente a 18 ampere, programma avvio ricarica alle 9 e 00 a 16 ampere, oppure arresta la ricarica.",
                should_end_session=False
            )

        if intent_name in ("AMAZON.CancelIntent", "AMAZON.StopIntent"):
            return build_speech("Va bene, a presto.", should_end_session=True)

        if intent_name == "AMAZON.FallbackIntent":
            return build_speech(
                "Non ho capito il comando. Riprova dicendo ad esempio: avvia la ricarica a 16 ampere.",
                should_end_session=False
            )

        # Inoltra tutti gli intent personalizzati direttamente a Home Assistant (/api/alexa)
        payload = json.dumps(clean_empty_slots(event)).encode("utf-8")
        req = urllib.request.Request(
            HA_ALEXA_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {HA_TOKEN}"
            },
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return build_speech(f"Home Assistant ha risposto con errore {e.code}. Verifica il token o la configurazione.")
        except Exception:
            return build_speech("Non riesco a raggiungere Home Assistant in questo momento. Controlla che il server sia acceso.")

    return build_speech("Comando non supportato.")
