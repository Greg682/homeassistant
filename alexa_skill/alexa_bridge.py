#!/usr/bin/env python3
"""
Ponte leggero locale tra Amazon Alexa Custom Skill ("mia citroen", via Tailscale Funnel)
e Home Assistant (/api/alexa e REST API con Bearer Token).
Supporta:
- Comandi vocali su tutti gli Echo (Dot, Flex, Show).
- Schermata interattiva touch APL (Alexa Presentation Language) su Echo Show 8 e Pallade (Echo Show 5)
  con stato live Citroën e-C4, Wallbox, Fotovoltaico e pulsanti touch (Avvia/Arresta, Ampere,
  Preclimatizzazione, Solo da solare, Gestione Automatica Corrente, Aggiorna).
Ascolta solo su 127.0.0.1:8124.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8124
HA_BASE_URL = "http://127.0.0.1:8123"
HA_ALEXA_URL = f"{HA_BASE_URL}/api/alexa"
ENV_FILE = "/opt/homeassistant/alexa_bridge.env"
APL_TOKEN = "wallbox-c4-dashboard"

# Entita Home Assistant
ENT_CAVO = "sensor.stato_cavo_colonnina"
ENT_WB_SWITCH = "switch.ev_mobility_wouej_7kw_ev_charger_new_charging_switch"
ENT_WB_VOLT = "sensor.ev_mobility_wouej_7kw_ev_charger_new_voltage"
ENT_WB_CUR_SET = "number.ev_mobility_wouej_7kw_ev_charger_new_charging_current"
ENT_WB_CUR_REAL = "sensor.corrente_reale_ricarica"
ENT_WB_PWR_KW = "sensor.potenza_ricarica_kw"
ENT_WB_SESS_KWH = "sensor.ev_mobility_wouej_7kw_ev_charger_new_session_energy"
ENT_SLIDER_AMP = "input_number.slider_corrente_ricarica"
ENT_AVVIO_REQ = "input_boolean.avvio_ricarica_richiesto"
ENT_PROG_ATTIVO = "input_boolean.avvio_programmato_attivo"
ENT_AUTO_CUR = "input_boolean.gestione_automatica_corrente"
ENT_SOLO_SOLARE = "input_boolean.fv_solo_solare_attivo"
ENT_SOLAR_W = "sensor.sunnyboy_potenza_solare"

ENT_C4_BAT = "sensor.ev_mobility_vr7bczkxcme040980_batteria"
ENT_C4_KM = "sensor.ev_mobility_vr7bczkxcme040980_autonomia"
ENT_C4_KWH = "sensor.ev_mobility_vr7bczkxcme040980_batteria_residua"
ENT_C4_SOH = "sensor.ev_mobility_vr7bczkxcme040980_soh_resistenza_batteria"
ENT_C4_CLIMA = "binary_sensor.ev_mobility_vr7bczkxcme040980_precondizionamento"
ENT_C4_WAKE = "button.ev_mobility_vr7bczkxcme040980_svegliati"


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


def supports_apl(event):
    ifaces = (
        event.get("context", {})
        .get("System", {})
        .get("device", {})
        .get("supportedInterfaces", {})
    )
    return isinstance(ifaces, dict) and "Alexa.Presentation.APL" in ifaces


def ha_get_states(ha_token):
    req = urllib.request.Request(
        f"{HA_BASE_URL}/api/states",
        headers={"Authorization": f"Bearer {ha_token}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            arr = json.loads(resp.read().decode("utf-8"))
            return {item["entity_id"]: item for item in arr}
    except Exception as e:
        sys.stderr.write(f"[alexa_bridge] Errore lettura stati HA: {e}\n")
        return {}


def ha_call_service(ha_token, domain, service, payload):
    url = f"{HA_BASE_URL}/api/services/{domain}/{service}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {ha_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            resp.read()
            return True
    except Exception as e:
        sys.stderr.write(f"[alexa_bridge] Errore servizio {domain}.{service}: {e}\n")
        return False


def _st(states, eid, default=""):
    val = states.get(eid, {}).get("state")
    if val in (None, "unknown", "unavailable", "none"):
        return default
    return str(val)


def _flt(states, eid, default=0.0):
    val = _st(states, eid, "")
    if not val:
        return default
    try:
        return float(val)
    except Exception:
        return default


def _btn(label, bg_color, border_color, event_args, flex=1, text_color="#FFFFFF", font_size="3.0vh"):
    return {
        "type": "TouchWrapper",
        "grow": flex,
        "height": "100%",
        "onPress": {
            "type": "SendEvent",
            "arguments": event_args,
        },
        "item": {
            "type": "Frame",
            "width": "100%",
            "height": "100%",
            "backgroundColor": bg_color,
            "borderColor": border_color,
            "borderWidth": 2,
            "borderRadius": 12,
            "item": {
                "type": "Container",
                "width": "100%",
                "height": "100%",
                "alignItems": "center",
                "justifyContent": "center",
                "item": {
                    "type": "Text",
                    "text": label,
                    "color": text_color,
                    "fontSize": font_size,
                    "fontWeight": "700",
                    "textAlign": "center",
                    "maxLines": 1,
                },
            },
        },
    }


def build_apl_directive(states, notice=""):
    cavo = _st(states, ENT_CAVO, "Scollegato")
    wb_sw = _st(states, ENT_WB_SWITCH, "off")
    is_charging = (cavo == "In carica") or (wb_sw == "on")
    is_connected = cavo in ("Collegato", "In carica")

    if is_charging:
        cavo_bg, cavo_lbl = "#2E7D32", "⚡ IN CARICA"
    elif is_connected:
        cavo_bg, cavo_lbl = "#EF6C00", "🔌 COLLEGATO"
    else:
        cavo_bg, cavo_lbl = "#C62828", "✕ SCOLLEGATO"

    bat_raw = _st(states, ENT_C4_BAT, "")
    bat_ok = bat_raw != ""
    bat = int(round(float(bat_raw))) if bat_ok else 0
    bat_pct = max(0, min(100, bat))
    bat_col = "#4CAF50" if bat >= 50 else ("#FF9800" if bat >= 25 else "#EF5350")
    km = int(round(_flt(states, ENT_C4_KM, 0)))
    kwh_res = f"{_flt(states, ENT_C4_KWH, 0):.1f}".replace(".", ",")
    soh = int(round(_flt(states, ENT_C4_SOH, 0)))

    amp_set = max(10, min(32, int(round(_flt(states, ENT_SLIDER_AMP, 16)))))
    amp_real = f"{_flt(states, ENT_WB_CUR_REAL, 0):.1f}".replace(".", ",")
    pwr_kw = f"{_flt(states, ENT_WB_PWR_KW, 0):.2f}".replace(".", ",")
    volt = int(round(_flt(states, ENT_WB_VOLT, 0)))
    sess_kwh = f"{_flt(states, ENT_WB_SESS_KWH, 0):.2f}".replace(".", ",")
    solar_w = int(round(_flt(states, ENT_SOLAR_W, 0)))

    clima_on = _st(states, ENT_C4_CLIMA, "off") == "on"
    solar_on = _st(states, ENT_SOLO_SOLARE, "off") == "on"
    auto_cur_on = _st(states, ENT_AUTO_CUR, "off") == "on"

    # Bottoni selettore corrente (- | 10A | 16A | 20A | 24A | +)
    amp_buttons = [
        _btn("− 1A", "#1E293B", "#475569", ["step_amp", -1], flex=1, font_size="2.9vh"),
    ]
    for preset in (10, 16, 20, 24):
        active = amp_set == preset
        amp_buttons.append(
            {
                "type": "Container",
                "width": "1.2vw",
            }
        )
        amp_buttons.append(
            _btn(
                f"{preset} A",
                "#1976D2" if active else "#1E293B",
                "#64B5F6" if active else "#334155",
                ["set_amp", preset],
                flex=1,
                font_size="3.0vh",
            )
        )
    amp_buttons.append({"type": "Container", "width": "1.2vw"})
    amp_buttons.append(
        _btn("+ 1A", "#1E293B", "#475569", ["step_amp", 1], flex=1, font_size="2.9vh")
    )

    # Pulsante principale Avvia / Arresta
    if is_charging:
        main_lbl, main_bg, main_bd = "🛑 ARRESTA RICARICA", "#C62828", "#EF5350"
    elif is_connected:
        main_lbl, main_bg, main_bd = "⚡ AVVIA RICARICA", "#2E7D32", "#66BB6A"
    else:
        main_lbl, main_bg, main_bd = "🔌 CAVO SCOLLEGATO", "#334155", "#64748B"

    clima_lbl = "🔥 CLIMA ATTIVO" if clima_on else "❄️ PRECLIMA"
    clima_bg = "#E65100" if clima_on else "#1E293B"
    clima_bd = "#FF9800" if clima_on else "#475569"

    solar_lbl = "☀️ SOLO SOLARE ON" if solar_on else "☀️ SOLO SOLARE"
    solar_bg = "#C62828" if solar_on else "#1E293B"
    solar_bd = "#EF5350" if solar_on else "#475569"

    auto_lbl = "⚡ AUTO VOLT ON" if auto_cur_on else "⚡ AUTO VOLT"
    auto_bg = "#C62828" if auto_cur_on else "#1E293B"
    auto_bd = "#EF5350" if auto_cur_on else "#475569"

    subtitle_txt = notice if notice else f"Corrente impostata: {amp_set} A • Tocca un pulsante per comandare"

    apl_doc = {
        "type": "APL",
        "version": "1.8",
        "theme": "dark",
        "mainTemplate": {
            "items": [
                {
                    "type": "Container",
                    "width": "100vw",
                    "height": "100vh",
                    "backgroundColor": "#0B1220",
                    "paddingLeft": "3vw",
                    "paddingRight": "3vw",
                    "paddingTop": "2.5vh",
                    "paddingBottom": "2.5vh",
                    "direction": "column",
                    "justifyContent": "spaceBetween",
                    "items": [
                        # 1. HEADER BAR
                        {
                            "type": "Container",
                            "width": "100%",
                            "height": "12vh",
                            "direction": "row",
                            "alignItems": "center",
                            "justifyContent": "spaceBetween",
                            "items": [
                                {
                                    "type": "Text",
                                    "text": "🚗 Citroën ë-C4 • Wallbox 7kW",
                                    "color": "#F8FAFC",
                                    "fontSize": "4.0vh",
                                    "fontWeight": "700",
                                    "maxLines": 1,
                                    "shrink": 1,
                                },
                                {
                                    "type": "Container",
                                    "direction": "row",
                                    "alignItems": "center",
                                    "height": "9vh",
                                    "items": [
                                        {
                                            "type": "Frame",
                                            "backgroundColor": cavo_bg,
                                            "borderRadius": 20,
                                            "paddingLeft": "2vw",
                                            "paddingRight": "2vw",
                                            "height": "8.5vh",
                                            "item": {
                                                "type": "Container",
                                                "height": "100%",
                                                "justifyContent": "center",
                                                "item": {
                                                    "type": "Text",
                                                    "text": cavo_lbl,
                                                    "color": "#FFFFFF",
                                                    "fontSize": "2.9vh",
                                                    "fontWeight": "700",
                                                },
                                            },
                                        },
                                        {"type": "Container", "width": "1.5vw"},
                                        {
                                            "type": "TouchWrapper",
                                            "height": "8.5vh",
                                            "onPress": {
                                                "type": "SendEvent",
                                                "arguments": ["refresh"],
                                            },
                                            "item": {
                                                "type": "Frame",
                                                "backgroundColor": "#1E293B",
                                                "borderColor": "#475569",
                                                "borderWidth": 2,
                                                "borderRadius": 20,
                                                "paddingLeft": "2vw",
                                                "paddingRight": "2vw",
                                                "height": "100%",
                                                "item": {
                                                    "type": "Container",
                                                    "height": "100%",
                                                    "justifyContent": "center",
                                                    "item": {
                                                        "type": "Text",
                                                        "text": "🔄 Aggiorna",
                                                        "color": "#E2E8F0",
                                                        "fontSize": "2.8vh",
                                                        "fontWeight": "700",
                                                    },
                                                },
                                            },
                                        },
                                    ],
                                },
                            ],
                        },
                        # 2. TELEMETRIA AUTO + WALLBOX (2 CARD AFFIANCATE)
                        {
                            "type": "Container",
                            "width": "100%",
                            "height": "34vh",
                            "direction": "row",
                            "items": [
                                # Card sinistra: Batteria Citroën e-C4
                                {
                                    "type": "Frame",
                                    "grow": 1,
                                    "height": "100%",
                                    "backgroundColor": "#131F35",
                                    "borderColor": "#243554",
                                    "borderWidth": 2,
                                    "borderRadius": 16,
                                    "paddingLeft": "2.2vw",
                                    "paddingRight": "2.2vw",
                                    "paddingTop": "2vh",
                                    "paddingBottom": "2vh",
                                    "item": {
                                        "type": "Container",
                                        "width": "100%",
                                        "height": "100%",
                                        "direction": "column",
                                        "justifyContent": "spaceBetween",
                                        "items": [
                                            {
                                                "type": "Container",
                                                "width": "100%",
                                                "direction": "row",
                                                "justifyContent": "spaceBetween",
                                                "alignItems": "center",
                                                "items": [
                                                    {
                                                        "type": "Text",
                                                        "text": "🔋 BATTERIA AUTO",
                                                        "color": "#94A3B8",
                                                        "fontSize": "2.7vh",
                                                        "fontWeight": "700",
                                                    },
                                                    {
                                                        "type": "Text",
                                                        "text": f"{bat}%" if bat_ok else "N/D",
                                                        "color": bat_col,
                                                        "fontSize": "5.8vh",
                                                        "fontWeight": "800",
                                                    },
                                                ],
                                            },
                                            # Barra grafica carica
                                            {
                                                "type": "Frame",
                                                "width": "100%",
                                                "height": "3.6vh",
                                                "backgroundColor": "#26344D",
                                                "borderRadius": 12,
                                                "item": {
                                                    "type": "Frame",
                                                    "width": f"{bat_pct}%",
                                                    "height": "100%",
                                                    "backgroundColor": bat_col,
                                                    "borderRadius": 12,
                                                },
                                            },
                                            {
                                                "type": "Text",
                                                "text": f"🛣️ {km} km   •   ⚡ {kwh_res} kWh   •   💚 SOH {soh}%",
                                                "color": "#E2E8F0",
                                                "fontSize": "2.9vh",
                                                "fontWeight": "600",
                                                "maxLines": 1,
                                            },
                                        ],
                                    },
                                },
                                {"type": "Container", "width": "2vw"},
                                # Card destra: Wallbox & Solare
                                {
                                    "type": "Frame",
                                    "grow": 1,
                                    "height": "100%",
                                    "backgroundColor": "#131F35",
                                    "borderColor": "#243554",
                                    "borderWidth": 2,
                                    "borderRadius": 16,
                                    "paddingLeft": "2.2vw",
                                    "paddingRight": "2.2vw",
                                    "paddingTop": "2vh",
                                    "paddingBottom": "2vh",
                                    "item": {
                                        "type": "Container",
                                        "width": "100%",
                                        "height": "100%",
                                        "direction": "column",
                                        "justifyContent": "spaceBetween",
                                        "items": [
                                            {
                                                "type": "Container",
                                                "width": "100%",
                                                "direction": "row",
                                                "justifyContent": "spaceBetween",
                                                "alignItems": "center",
                                                "items": [
                                                    {
                                                        "type": "Text",
                                                        "text": "⚡ WALLBOX & SOLARE",
                                                        "color": "#94A3B8",
                                                        "fontSize": "2.7vh",
                                                        "fontWeight": "700",
                                                    },
                                                    {
                                                        "type": "Text",
                                                        "text": f"{amp_set} A",
                                                        "color": "#38BDF8",
                                                        "fontSize": "5.2vh",
                                                        "fontWeight": "800",
                                                    },
                                                ],
                                            },
                                            {
                                                "type": "Text",
                                                "text": f"Reale: {amp_real} A ({pwr_kw} kW)  •  Sessione: {sess_kwh} kWh",
                                                "color": "#F1F5F9",
                                                "fontSize": "2.8vh",
                                                "fontWeight": "600",
                                                "maxLines": 1,
                                            },
                                            {
                                                "type": "Text",
                                                "text": f"🔌 Rete: {volt} V   •   ☀️ Solare: {solar_w} W",
                                                "color": "#FDE047",
                                                "fontSize": "2.9vh",
                                                "fontWeight": "700",
                                                "maxLines": 1,
                                            },
                                        ],
                                    },
                                },
                            ],
                        },
                        # 3. RIGA STATO / MESSAGGIO RAPIDO
                        {
                            "type": "Text",
                            "width": "100%",
                            "text": subtitle_txt,
                            "color": "#93C5FD",
                            "fontSize": "2.6vh",
                            "fontWeight": "600",
                            "textAlign": "center",
                            "maxLines": 1,
                        },
                        # 4. RIGA PULSANTI CORRENTE (- | 10A | 16A | 20A | 24A | +)
                        {
                            "type": "Container",
                            "width": "100%",
                            "height": "15vh",
                            "direction": "row",
                            "alignItems": "center",
                            "items": amp_buttons,
                        },
                        # 5. RIGA PULSANTI AZIONI PRINCIPALI
                        {
                            "type": "Container",
                            "width": "100%",
                            "height": "17vh",
                            "direction": "row",
                            "alignItems": "center",
                            "items": [
                                _btn(main_lbl, main_bg, main_bd, ["toggle_charge"], flex=2, font_size="3.1vh"),
                                {"type": "Container", "width": "1.5vw"},
                                _btn(clima_lbl, clima_bg, clima_bd, ["toggle_clima"], flex=1, font_size="2.7vh"),
                                {"type": "Container", "width": "1.5vw"},
                                _btn(solar_lbl, solar_bg, solar_bd, ["toggle_solar"], flex=1, font_size="2.6vh"),
                                {"type": "Container", "width": "1.5vw"},
                                _btn(auto_lbl, auto_bg, auto_bd, ["toggle_auto_cur"], flex=1, font_size="2.6vh"),
                            ],
                        },
                    ],
                }
            ]
        },
    }

    return {
        "type": "Alexa.Presentation.APL.RenderDocument",
        "token": APL_TOKEN,
        "document": apl_doc,
    }


def build_speech(text, should_end_session=True, reprompt=None, directives=None):
    resp = {
        "version": "1.0",
        "response": {
            "shouldEndSession": should_end_session,
        },
    }
    if text:
        resp["response"]["outputSpeech"] = {
            "type": "PlainText",
            "text": text,
        }
    if reprompt:
        resp["response"]["reprompt"] = {
            "outputSpeech": {
                "type": "PlainText",
                "text": reprompt,
            }
        }
    if directives:
        resp["response"]["directives"] = directives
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


def handle_apl_user_event(event, ha_token):
    args = event.get("request", {}).get("arguments", []) or []
    action = str(args[0]) if args else ""
    states = ha_get_states(ha_token)
    cavo = _st(states, ENT_CAVO, "Scollegato")
    wb_sw = _st(states, ENT_WB_SWITCH, "off")
    is_charging = (cavo == "In carica") or (wb_sw == "on")
    is_connected = cavo in ("Collegato", "In carica")
    cur_amp = max(10, min(32, int(round(_flt(states, ENT_SLIDER_AMP, 16)))))

    speech = ""
    notice = ""

    if action == "toggle_charge":
        if is_charging:
            ha_call_service(ha_token, "switch", "turn_off", {"entity_id": ENT_WB_SWITCH})
            ha_call_service(
                ha_token,
                "input_boolean",
                "turn_off",
                {"entity_id": [ENT_AVVIO_REQ, ENT_PROG_ATTIVO]},
            )
            speech = "Ricarica arrestata."
            notice = "🛑 Ricarica arrestata"
        elif is_connected:
            ha_call_service(ha_token, "input_boolean", "turn_on", {"entity_id": ENT_AVVIO_REQ})
            ha_call_service(ha_token, "input_boolean", "turn_off", {"entity_id": ENT_PROG_ATTIVO})
            ha_call_service(ha_token, "switch", "turn_on", {"entity_id": ENT_WB_SWITCH})
            speech = f"Ricarica avviata a {cur_amp} ampere."
            notice = f"⚡ Ricarica avviata a {cur_amp} A"
        else:
            speech = "Il cavo non è collegato all'auto."
            notice = "⚠️ Collega il cavo all'auto prima di avviare"

    elif action in ("set_amp", "step_amp"):
        if action == "set_amp" and len(args) > 1:
            new_amp = max(10, min(32, int(float(args[1]))))
        else:
            delta = int(float(args[1])) if len(args) > 1 else 0
            new_amp = max(10, min(32, cur_amp + delta))
        ha_call_service(ha_token, "input_number", "set_value", {"entity_id": ENT_SLIDER_AMP, "value": new_amp})
        ha_call_service(ha_token, "number", "set_value", {"entity_id": ENT_WB_CUR_SET, "value": new_amp})
        speech = f"Corrente a {new_amp} ampere."
        notice = f"🎚️ Corrente impostata a {new_amp} A"

    elif action == "toggle_clima":
        clima_on = _st(states, ENT_C4_CLIMA, "off") == "on"
        ha_call_service(ha_token, "script", "toggle_precondizionamento_c4", {})
        speech = "Arresto la climatizzazione." if clima_on else "Avvio la preclimatizzazione della Citroën."
        notice = "❄️ Arresto clima inviato" if clima_on else "🔥 Preclimatizzazione avviata"

    elif action == "toggle_solar":
        if not is_connected:
            speech = "Collega il cavo all'auto per attivare solo da solare."
            notice = "⚠️ Solo da solare richiede cavo collegato"
        else:
            sol_on = _st(states, ENT_SOLO_SOLARE, "off") == "on"
            ha_call_service(
                ha_token,
                "input_boolean",
                "turn_off" if sol_on else "turn_on",
                {"entity_id": ENT_SOLO_SOLARE},
            )
            speech = "Solo da solare disattivato." if sol_on else "Solo da solare attivato."
            notice = "☀️ Solo da solare disattivato" if sol_on else "☀️ Solo da solare attivo"

    elif action == "toggle_auto_cur":
        ac_on = _st(states, ENT_AUTO_CUR, "off") == "on"
        ha_call_service(
            ha_token,
            "input_boolean",
            "turn_off" if ac_on else "turn_on",
            {"entity_id": ENT_AUTO_CUR},
        )
        speech = "Gestione automatica corrente disattivata." if ac_on else "Gestione automatica corrente attivata."
        notice = "⚡ Auto Volt disattivato" if ac_on else "⚡ Gestione Automatica Corrente attiva"

    elif action == "refresh":
        ha_call_service(ha_token, "button", "press", {"entity_id": ENT_C4_WAKE})
        speech = "Aggiornato."
        notice = "🔄 Dati aggiornati (risveglio auto inviato)"

    # Breve attesa per rileggere gli stati appena aggiornati
    time.sleep(0.4)
    fresh_states = ha_get_states(ha_token) or states
    apl_dir = build_apl_directive(fresh_states, notice=notice)
    return build_speech(speech, should_end_session=False, directives=[apl_dir])


def handle_alexa_event(event, ha_token):
    req_type = event.get("request", {}).get("type", "")
    has_apl = supports_apl(event)

    if req_type == "Alexa.Presentation.APL.UserEvent":
        return handle_apl_user_event(event, ha_token)

    if req_type == "LaunchRequest":
        directives = None
        if has_apl:
            states = ha_get_states(ha_token)
            directives = [build_apl_directive(states)]
        return build_speech(
            "Ricarica auto pronta.",
            should_end_session=False,
            reprompt="Ricarica auto pronta. Dimmi cosa vuoi fare.",
            directives=directives,
        )

    if req_type == "SessionEndedRequest":
        return {"version": "1.0", "response": {"shouldEndSession": True}}

    if req_type == "IntentRequest":
        intent_name = event.get("request", {}).get("intent", {}).get("name", "")

        if intent_name == "AMAZON.HelpIntent":
            directives = [build_apl_directive(ha_get_states(ha_token))] if has_apl else None
            return build_speech(
                "Puoi dire: stato, avvia la ricarica a 16 ampere, imposta la corrente a 18 ampere, programma avvio ricarica alle 23 e 00, oppure arresta la ricarica.",
                should_end_session=False,
                directives=directives,
            )

        if intent_name in ("AMAZON.CancelIntent", "AMAZON.StopIntent"):
            return build_speech("Va bene, a presto.", should_end_session=True)

        if intent_name == "AMAZON.FallbackIntent":
            directives = [build_apl_directive(ha_get_states(ha_token))] if has_apl else None
            return build_speech(
                "Non ho capito il comando. Riprova dicendo ad esempio: stato, oppure avvia la ricarica a 16 ampere.",
                should_end_session=False,
                directives=directives,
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
                ha_resp = json.loads(resp.read().decode("utf-8"))
                if has_apl and isinstance(ha_resp, dict) and isinstance(ha_resp.get("response"), dict):
                    time.sleep(0.3)
                    fresh_states = ha_get_states(ha_token)
                    ha_resp["response"]["directives"] = [build_apl_directive(fresh_states)]
                    ha_resp["response"]["shouldEndSession"] = False
                return ha_resp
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
        f"[alexa_bridge] In ascolto su http://{LISTEN_HOST}:{LISTEN_PORT} (voce + APL touchscreen)\n"
    )
    sys.stdout.flush()
    server.serve_forever()
