#!/usr/bin/env python3
"""
Wallbox Automatic Current & Solar Charging Manager per Home Assistant.
Gestisce in modo deterministico e persistente:
1. Gestione Automatica Corrente (basata su tensione Wallbox):
   - Aumento: tensione > 225 V stabile >= 3 min -> +1 A (max +3 A da iniziale, max 24 A).
   - Riduzione: corrente iniziale > 12 A e tensione < 200 V -> -1 A fino a 10 A.
   - Recupero: +1 A ogni 3 min se risale >= +5 V; ripristino a corrente iniziale se >= 220 V.
   - Arresto emergenza: < 190 V a 10 A -> stop immediato + notifica.
   - Riavvio automatico: dopo 15 min di attesa (con tensione a vuoto >= 200 V stabile >= 30 s,
     se cavo mai staccato e nessuna interazione manuale) -> riparte da 10 A e risale gradualmente.
   - Fascia diurna (08:00-22:00): Annunci Alexa (tutti i dispositivi via script.annuncio_alexa_wallbox)
     + Email Gmail (max 1 notifica ogni 5 minuti per incrementi/riduzioni; immediata su emergenza/riavvio).
   - Fascia notturna silenziosa (22:00-08:00): nessun annuncio Alexa; invia solo 1 Email alla prima
     modifica della sessione e 1 Email finale di riepilogo al termine della ricarica con il report
     completo di tutti gli eventi verificatisi (incluse emergenze, riavvii da 10 A e risalite).
   - Storico persistente JSON (ultime 2 modifiche + tabella completa) con pulsante Cancella.

2. Ricarica con Fotovoltaico (attiva solo a cavo collegato):
   - Modalita Avvio/Arresto a soglie fisse (Avvio 500-4000 W + Ampere 10-32 A; Arresto 500-4000 W).
   - Modalita Solo da solare (soglia 1000-4000 W step 500 W):
     * Esclude Gestione Automatica Corrente e Avvio/Arresto Solare.
     * Avvia a 10 A quando Potenza Solare >= soglia (stabile 30 s).
     * Modula Ampere = clamp(round(Potenza_Solare / 230), 10, 24) a passi fluidi.
     * Arresta se Potenza Solare < (soglia - 500 W) continua per 2,5 minuti (anti-nuvole).
     * Storico persistente sessioni (avvio, potenza avvio, kWh caricati, ora interruzione) cancellabile.
"""

import json
import os
import signal
import smtplib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Rome")
HA_URL = "http://127.0.0.1:8123"
HA_ENV_FILE = "/opt/homeassistant/alexa_bridge.env"
MAIL_ENV_FILE = "/opt/homeassistant/sunnyboy_mail.env"
STATE_FILE = "/opt/homeassistant/wallbox_manager_state.json"
LOG_FILE = "/var/log/wallbox_manager.log"

MQTT_HOST = "127.0.0.1"
TOPIC_CUR_HIST = "wallbox/manager/current_history"
TOPIC_SOL_HIST = "wallbox/manager/solar_history"
TOPIC_CMD = "wallbox/manager/command"

MAIL_TO_DEFAULT = "grangelino@gmail.com"
MAIL_FROM_NAME = "Home Assistant"
MAIL_SUBJECT = "Gestione corrente di ricarica"
MAIL_SUBJECT_REPORT = "Gestione corrente di ricarica - Riepilogo finale"

QUIET_START_HOUR = 22         # Inizio fascia notturna silenziosa (22:00)
QUIET_END_HOUR = 8            # Fine fascia notturna silenziosa (08:00)

# Entita Home Assistant
ENT_CAVO = "sensor.stato_cavo_colonnina"
ENT_WB_SWITCH = "switch.ev_mobility_wouej_7kw_ev_charger_new_charging_switch"
ENT_WB_VOLTAGE = "sensor.ev_mobility_wouej_7kw_ev_charger_new_voltage"
ENT_WB_CURRENT_SET = "number.ev_mobility_wouej_7kw_ev_charger_new_charging_current"
ENT_WB_CURRENT_REAL = "sensor.corrente_reale_ricarica"
ENT_WB_SESSION_KWH = "sensor.ev_mobility_wouej_7kw_ev_charger_new_session_energy"
ENT_WB_TOTAL_KWH = "sensor.ev_mobility_wouej_7kw_ev_charger_new_total_energy"
ENT_SLIDER_AMP = "input_number.slider_corrente_ricarica"
ENT_AVVIO_RICHIESTO = "input_boolean.avvio_ricarica_richiesto"
ENT_SOLAR_W = "sensor.sunnyboy_potenza_solare"

ENT_AUTO_CUR = "input_boolean.gestione_automatica_corrente"
ENT_FV_SS_ON = "input_boolean.fv_avvio_arresto_attivo"
ENT_FV_START_W = "input_number.fv_soglia_avvio_w"
ENT_FV_START_AMP = "input_number.fv_ampere_avvio"
ENT_FV_STOP_W = "input_number.fv_soglia_arresto_w"
ENT_FV_SOLO_ON = "input_boolean.fv_solo_solare_attivo"
ENT_FV_SOLO_W = "input_number.fv_soglia_solo_solare_w"

# Costanti temporali e soglie (concordate con l'utente)
POLL_SEC = 5
INC_VOLTAGE_THRESHOLD = 225.0
INC_STABLE_SEC = 180          # 3 minuti sopra 225 V
INC_COOLDOWN_SEC = 180        # almeno 3 minuti tra incrementi
INC_MAX_DELTA = 3             # max +3 A rispetto alla corrente iniziale
INC_MAX_AMP = 24              # mai sopra 24 A

DEC_VOLTAGE_THRESHOLD = 200.0
DEC_STABLE_SEC = 15           # 15 s filtro glitch
DEC_STEP_COOLDOWN_SEC = 90    # 90 s tra un -1 A e il successivo
DEC_MIN_INIT_AMP = 12         # riduce se corrente iniziale > 12 A
MIN_AMP = 10                  # minimo fisico stabile WOUEJ + e-C4

EMERG_VOLTAGE_THRESHOLD = 190.0
EMERG_STABLE_SEC = 15
RESUME_WAIT_SEC = 900         # 15 minuti di attesa dopo arresto < 190 V
RESUME_VOLTAGE_THRESHOLD = 200.0
RESUME_STABLE_SEC = 30        # 30 s stabili >= 200 V prima di riprovare da 10 A

RECOV_RISE_DELTA_V = 5.0      # +5 V per +1 A di recupero
RECOV_FULL_VOLTAGE = 220.0    # >= 220 V -> ripristina iniziale
RECOV_FULL_STABLE_SEC = 30

NOTIFY_THROTTLE_SEC = 300     # max 1 notifica (Alexa + email) ogni 5 minuti

SOLAR_START_STABLE_SEC = 30   # 30 s sopra soglia per avviare
SOLAR_STOP_STABLE_SEC = 150   # 2,5 minuti sotto soglia per arrestare (anti-nuvole)
SOLAR_MOD_COOLDOWN_SEC = 60   # 60 s tra modulazioni Ampere
SOLAR_MIN_AMP = 10
SOLAR_MAX_AMP = 24
SOLAR_DROP_HYSTERESIS_W = 500.0

MAX_HISTORY_ITEMS = 200


def log(msg):
    line = f"[{datetime.now(TZ).strftime('%d/%m/%Y %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_env(path):
    cfg = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
        except Exception as e:
            log(f"Errore lettura {path}: {e}")
    return cfg


def parse_float(states, entity_id, default=0.0):
    st = states.get(entity_id, {}).get("state")
    if st in (None, "", "unknown", "unavailable", "none"):
        return default
    try:
        return float(st)
    except Exception:
        return default


def parse_str(states, entity_id, default=""):
    st = states.get(entity_id, {}).get("state")
    if st in (None, "unknown", "unavailable"):
        return default
    return str(st)


def now_str(fmt="%d/%m/%Y %H:%M"):
    return datetime.now(TZ).strftime(fmt)


def is_night_quiet_hours(dt=None):
    h = (dt or datetime.now(TZ)).hour
    return h >= QUIET_START_HOUR or h < QUIET_END_HOUR


class WallboxManager:
    def __init__(self):
        self.running = True
        self.lock = threading.Lock()
        self.ha_token = ""
        self.state = {
            "current_history": [],
            "solar_history": [],
            "runtime": {},
        }
        self._load_state()
        self._init_runtime_vars()

    def _init_runtime_vars(self):
        rt = self.state.get("runtime", {})
        # Stato Gestione Automatica Corrente
        self.auto_session_init = bool(rt.get("auto_session_init", False))
        self.init_amp = int(rt.get("init_amp", 16))
        self.init_voltage = float(rt.get("init_voltage", 230.0))
        self.expected_amp = rt.get("expected_amp", None)
        self.last_daemon_action_ts = 0.0
        self.last_start_cmd_ts = 0.0
        self.low_voltage_active = bool(rt.get("low_voltage_active", False))
        self.gradual_resume = bool(rt.get("gradual_resume", False))
        self.voltage_at_drop = float(rt.get("voltage_at_drop", 200.0))
        self.emergency_stopped = bool(rt.get("emergency_stopped", False))
        self.emergency_stop_ts = float(rt.get("emergency_stop_ts", 0.0))
        self.manual_interaction = bool(rt.get("manual_interaction", False))
        self.last_inc_ts = float(rt.get("last_inc_ts", 0.0))
        self.last_dec_ts = float(rt.get("last_dec_ts", 0.0))
        self.last_notify_ts = float(rt.get("last_notify_ts", 0.0))
        self.session_start_str = str(rt.get("session_start_str", ""))
        self.session_events = list(rt.get("session_events", []))
        self.night_first_email_sent = bool(rt.get("night_first_email_sent", False))
        self.night_events_recorded = bool(rt.get("night_events_recorded", False))

        self.high_v_since = None
        self.low_v_since = None
        self.emerg_v_since = None
        self.resume_v_since = None
        self.recov_220_since = None

        # Stato Fotovoltaico
        self.fv_ss_start_since = None
        self.fv_ss_stop_since = None
        self.solo_start_since = None
        self.solo_stop_since = None
        self.last_solo_mod_ts = 0.0
        self.active_solar_session = rt.get("active_solar_session", None)

        # Edge detection per mutua esclusione
        self.prev_fv_solo_on = False
        self.prev_fv_ss_on = False
        self.prev_auto_cur_on = False

        # Testi di stato per UI
        self.cur_status_text = "In attesa di attivazione"
        self.sol_status_text = "In attesa di attivazione"
        self.last_pub_cur_hash = ""
        self.last_pub_sol_hash = ""

    def _load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.state["current_history"] = data.get("current_history", [])[:MAX_HISTORY_ITEMS]
                    self.state["solar_history"] = data.get("solar_history", [])[:MAX_HISTORY_ITEMS]
                    self.state["runtime"] = data.get("runtime", {})
            except Exception as e:
                log(f"Errore caricamento stato persistente: {e}")

    def _save_state(self):
        self.state["runtime"] = {
            "auto_session_init": self.auto_session_init,
            "init_amp": self.init_amp,
            "init_voltage": self.init_voltage,
            "expected_amp": self.expected_amp,
            "low_voltage_active": self.low_voltage_active,
            "gradual_resume": self.gradual_resume,
            "voltage_at_drop": self.voltage_at_drop,
            "emergency_stopped": self.emergency_stopped,
            "emergency_stop_ts": self.emergency_stop_ts,
            "manual_interaction": self.manual_interaction,
            "last_inc_ts": self.last_inc_ts,
            "last_dec_ts": self.last_dec_ts,
            "last_notify_ts": self.last_notify_ts,
            "session_start_str": self.session_start_str,
            "session_events": self.session_events[-200:],
            "night_first_email_sent": self.night_first_email_sent,
            "night_events_recorded": self.night_events_recorded,
            "active_solar_session": self.active_solar_session,
        }
        tmp = STATE_FILE + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, STATE_FILE)
        except Exception as e:
            log(f"Errore salvataggio stato: {e}")

    # ---------------- HA REST API ----------------

    def _get_token(self):
        if not self.ha_token:
            cfg = load_env(HA_ENV_FILE)
            self.ha_token = cfg.get("HA_TOKEN", "")
        return self.ha_token

    def ha_get_states(self):
        tok = self._get_token()
        if not tok:
            return None
        req = urllib.request.Request(
            f"{HA_URL}/api/states",
            headers={"Authorization": f"Bearer {tok}"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                arr = json.loads(resp.read().decode("utf-8"))
                return {item["entity_id"]: item for item in arr}
        except Exception as e:
            log(f"Errore lettura stati HA: {e}")
            return None

    def ha_call_service(self, domain, service, payload):
        tok = self._get_token()
        if not tok:
            log("HA_TOKEN mancante, impossibile chiamare servizio HA.")
            return False
        url = f"{HA_URL}/api/services/{domain}/{service}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {tok}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                resp.read()
                return True
        except Exception as e:
            log(f"Errore chiamata HA {domain}.{service} ({payload}): {e}")
            return False

    def set_charging_current(self, amps):
        amps = max(MIN_AMP, min(32, int(round(amps))))
        self.expected_amp = amps
        self.last_daemon_action_ts = time.time()
        ok1 = self.ha_call_service("input_number", "set_value", {"entity_id": ENT_SLIDER_AMP, "value": amps})
        ok2 = self.ha_call_service("number", "set_value", {"entity_id": ENT_WB_CURRENT_SET, "value": amps})
        log(f"Impostata corrente wallbox -> {amps} A (slider={ok1}, wb={ok2})")
        return ok1 or ok2

    def start_charging(self):
        now = time.time()
        self.last_daemon_action_ts = now
        self.last_start_cmd_ts = now
        self.ha_call_service("input_boolean", "turn_on", {"entity_id": ENT_AVVIO_RICHIESTO})
        ok = self.ha_call_service("switch", "turn_on", {"entity_id": ENT_WB_SWITCH})
        log(f"Comando AVVIO ricarica inviato (ok={ok})")
        return ok

    def stop_charging(self):
        self.last_daemon_action_ts = time.time()
        ok = self.ha_call_service("switch", "turn_off", {"entity_id": ENT_WB_SWITCH})
        self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_AVVIO_RICHIESTO})
        log(f"Comando ARRESTO ricarica inviato (ok={ok})")
        return ok

    # ---------------- ALEXA & EMAIL ----------------

    def send_alexa_announcement(self, text):
        ok = self.ha_call_service("script", "annuncio_alexa_wallbox", {"messaggio": text})
        log(f"Annuncio Alexa inviato (ok={ok}): {text}")
        return ok

    def send_email(self, text, details="", subject=None, raw_body=None):
        cfg = load_env(MAIL_ENV_FILE)
        smtp_user = cfg.get("SMTP_USER", MAIL_TO_DEFAULT)
        smtp_pass = cfg.get("SMTP_PASS", "")
        smtp_host = cfg.get("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(cfg.get("SMTP_PORT", "587"))
        mail_to = cfg.get("MAIL_TO", MAIL_TO_DEFAULT)

        if not smtp_pass:
            log("SMTP_PASS mancante in sunnyboy_mail.env - email non inviata.")
            return False

        msg = EmailMessage()
        msg["From"] = f"{MAIL_FROM_NAME} <{smtp_user}>"
        msg["To"] = mail_to
        msg["Subject"] = subject or MAIL_SUBJECT
        if raw_body is not None:
            body = raw_body
        else:
            body = (
                f"{text}\n\n"
                f"Data e ora: {now_str('%d/%m/%Y %H:%M:%S')}\n"
            )
            if details:
                body += f"Dettagli: {details}\n"
        msg.set_content(body)

        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            log(f"Email inviata a {mail_to}: {subject or MAIL_SUBJECT} | {text[:120]}")
            return True
        except Exception as e:
            log(f"Errore invio email: {e}")
            return False

    def notify_event(self, text, details="", force=False, bypass_quiet=False):
        now = time.time()
        if not bypass_quiet and is_night_quiet_hours():
            self.night_events_recorded = True
            if not self.night_first_email_sent:
                self.night_first_email_sent = True
                self.last_notify_ts = now
                self._save_state()
                night_note = (
                    "Fascia notturna silenziosa (22:00-08:00): annunci Alexa disattivati. "
                    "Non verranno inviate altre email intermedie; al termine della ricarica "
                    "riceverai un'unica email di riepilogo con tutti gli eventi registrati."
                )
                full_details = f"{details}\n{night_note}" if details else night_note
                log(f"Fascia notturna (22:00-08:00): invio prima email della sessione (Alexa silenziata): {text}")
                threading.Thread(
                    target=self.send_email,
                    args=(text, full_details),
                    daemon=True,
                ).start()
            else:
                self._save_state()
                log(f"Fascia notturna (22:00-08:00): prima email già inviata, evento solo in storico/report: {text}")
            return

        if not force and (now - self.last_notify_ts) < NOTIFY_THROTTLE_SEC:
            log(f"Notifica soppressa per limite 5 min: {text}")
            return
        self.last_notify_ts = now
        self._save_state()
        # Invio asincrono per non bloccare il ciclo di controllo
        threading.Thread(
            target=self._do_notify_async,
            args=(text, details),
            daemon=True,
        ).start()

    def _do_notify_async(self, text, details):
        self.send_alexa_announcement(text)
        self.send_email(text, details)

    def _finalize_auto_session(self, reason, wb_sess_kwh=0.0, wb_v=0.0, cur_amp=None):
        events = list(self.session_events)
        should_send_report = self.night_events_recorded and len(events) > 0
        start_str = self.session_start_str or (events[0]["ts_str"] if events else now_str("%d/%m/%Y %H:%M"))
        init_amp = self.init_amp

        self.session_events = []
        self.night_first_email_sent = False
        self.night_events_recorded = False
        self.session_start_str = ""
        self._save_state()

        if not should_send_report:
            return

        end_str = now_str("%d/%m/%Y %H:%M:%S")
        lines = [
            "Riepilogo gestione corrente di ricarica (fascia notturna silenziosa 22:00-08:00)",
            "",
            f"Inizio sessione: {start_str}",
            f"Fine sessione: {end_str}",
            f"Esito: {reason}",
            f"Corrente iniziale di riferimento: {init_amp} A",
        ]
        if cur_amp is not None:
            lines.append(f"Corrente finale impostata: {cur_amp} A")
        if wb_v and wb_v > 50:
            lines.append(f"Tensione rilevata a fine sessione: {wb_v:.1f} V")
        if wb_sess_kwh and wb_sess_kwh > 0:
            lines.append(f"Energia erogata nella sessione: {wb_sess_kwh:.2f} kWh".replace(".", ","))
        lines.append(f"Totale eventi registrati: {len(events)}")
        lines.append("")
        lines.append("Dettaglio cronologico di tutti gli eventi:")
        for idx, ev in enumerate(events, 1):
            lines.append(f"{idx}. [{ev['ts_str']}] {ev['stato']} -> {ev['correzione']}")
        lines.append("")
        lines.append("Tutti gli eventi sono consultabili anche nello Storico in Home Assistant.")

        report_body = "\n".join(lines) + "\n"
        summary_label = f"Riepilogo finale ({len(events)} eventi, {reason})"
        log(f"Invio email di riepilogo finale sessione notturna ({len(events)} eventi, esito: {reason}).")
        threading.Thread(
            target=self.send_email,
            args=(summary_label, "", MAIL_SUBJECT_REPORT, report_body),
            daemon=True,
        ).start()

    # ---------------- STORICI & MQTT ----------------

    def add_current_history(self, stato, correzione, record_in_session=True):
        entry = {
            "ts_str": now_str("%d/%m/%Y %H:%M"),
            "stato": stato,
            "correzione": correzione,
        }
        with self.lock:
            self.state["current_history"].insert(0, entry)
            self.state["current_history"] = self.state["current_history"][:MAX_HISTORY_ITEMS]
            if record_in_session:
                night_now = is_night_quiet_hours()
                if night_now:
                    self.night_events_recorded = True
                self.session_events.append({
                    "ts_str": now_str("%d/%m/%Y %H:%M:%S"),
                    "stato": stato,
                    "correzione": correzione,
                    "night": night_now,
                })
                self.session_events = self.session_events[-200:]
            self._save_state()
        self.publish_current_history(force=True)

    def clear_current_history(self):
        with self.lock:
            self.state["current_history"] = []
            self._save_state()
        log("Storico Gestione Automatica Corrente cancellato dall'utente.")
        self.publish_current_history(force=True)

    def clear_solar_history(self):
        with self.lock:
            if self.active_solar_session:
                self.state["solar_history"] = [self._format_solar_entry(self.active_solar_session)]
            else:
                self.state["solar_history"] = []
            self._save_state()
        log("Storico Solo da solare cancellato dall'utente.")
        self.publish_solar_history(force=True)

    def _format_solar_entry(self, sess):
        return {
            "id": sess["id"],
            "start_str": sess["start_str"],
            "start_power_w": sess["start_power_w"],
            "kwh": round(float(sess.get("kwh", 0.0)), 2),
            "stop_str": sess.get("stop_str", "In corso..."),
        }

    def _upsert_solar_history_entry(self, sess):
        formatted = self._format_solar_entry(sess)
        with self.lock:
            hist = self.state["solar_history"]
            found = False
            for i, item in enumerate(hist):
                if item.get("id") == formatted["id"]:
                    hist[i] = formatted
                    found = True
                    break
            if not found:
                hist.insert(0, formatted)
            self.state["solar_history"] = hist[:MAX_HISTORY_ITEMS]
            self._save_state()
        self.publish_solar_history(force=True)

    def _mqtt_pub(self, topic, payload_obj):
        try:
            payload = json.dumps(payload_obj, ensure_ascii=False)
            subprocess.run(
                ["/usr/bin/mosquitto_pub", "-h", MQTT_HOST, "-t", topic, "-r", "-m", payload],
                check=False,
                timeout=5,
            )
        except Exception as e:
            log(f"Errore MQTT publish {topic}: {e}")

    def publish_current_history(self, force=False):
        with self.lock:
            hist = list(self.state["current_history"])
        if not hist:
            last2_md = "_Nessuna modifica effettuata finora._"
            full_md = "_Nessuna operazione registrata nello storico._"
        else:
            lines2 = ["**Ultime modifiche automatiche:**"]
            for row in hist[:2]:
                lines2.append(f"- **{row['ts_str']}** — {row['stato']} → {row['correzione']}")
            last2_md = "\n".join(lines2)

            tbl = [
                "| Data e Ora | Stato (V / A) | Correzione effettuata |",
                "| :--- | :--- | :--- |",
            ]
            for row in hist[:60]:
                tbl.append(f"| {row['ts_str']} | {row['stato']} | {row['correzione']} |")
            full_md = "\n".join(tbl)

        payload = {
            "count": len(hist),
            "status_text": self.cur_status_text,
            "last2_md": last2_md,
            "full_md": full_md,
        }
        sig = json.dumps(payload, sort_keys=True)
        if force or sig != self.last_pub_cur_hash:
            self.last_pub_cur_hash = sig
            self._mqtt_pub(TOPIC_CUR_HIST, payload)

    def publish_solar_history(self, force=False):
        with self.lock:
            hist = list(self.state["solar_history"])
        if not hist:
            full_md = "_Nessuna sessione Solo da solare registrata nello storico._"
        else:
            tbl = [
                "| Avvio | Potenza Solare Avvio | kWh Caricati | Interruzione |",
                "| :--- | :---: | :---: | :--- |",
            ]
            for row in hist[:60]:
                kwh_str = f"{float(row.get('kwh', 0.0)):.2f} kWh".replace(".", ",")
                tbl.append(
                    f"| {row['start_str']} | {row['start_power_w']} W | {kwh_str} | {row['stop_str']} |"
                )
            full_md = "\n".join(tbl)

        payload = {
            "count": len(hist),
            "status_text": self.sol_status_text,
            "full_md": full_md,
        }
        sig = json.dumps(payload, sort_keys=True)
        if force or sig != self.last_pub_sol_hash:
            self.last_pub_sol_hash = sig
            self._mqtt_pub(TOPIC_SOL_HIST, payload)

    # ---------------- LISTENER COMANDI MQTT ----------------

    def _mqtt_listener_loop(self):
        while self.running:
            try:
                proc = subprocess.Popen(
                    ["/usr/bin/mosquitto_sub", "-h", MQTT_HOST, "-t", TOPIC_CMD],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
                for line in proc.stdout:
                    cmd = line.strip().upper()
                    if not cmd:
                        continue
                    log(f"Comando MQTT ricevuto: {cmd}")
                    if cmd == "CLEAR_CURRENT":
                        self.clear_current_history()
                    elif cmd == "CLEAR_SOLAR":
                        self.clear_solar_history()
                    elif cmd == "TEST_NOTIFY":
                        self.notify_event(
                            "Test completato: il gestore della Wallbox è collegato correttamente ai dispositivi Alexa e alla posta elettronica.",
                            details="Test manuale dal server Home Assistant.",
                            force=True,
                            bypass_quiet=True,
                        )
                proc.wait()
            except Exception as e:
                log(f"Errore MQTT listener: {e}")
            time.sleep(3)

    # ---------------- LOGICA GESTIONE AUTOMATICA CORRENTE ----------------

    def _reset_auto_current(self, clear_emergency=True):
        self.auto_session_init = False
        self.low_voltage_active = False
        self.gradual_resume = False
        self.high_v_since = None
        self.low_v_since = None
        self.emerg_v_since = None
        self.recov_220_since = None
        if clear_emergency:
            self.emergency_stopped = False
            self.emergency_stop_ts = 0.0
            self.manual_interaction = False
            self.resume_v_since = None

    def _step_auto_current(self, now, cavo, is_connected, is_charging, wb_v, slider_amp, wb_sess_kwh, auto_on, solo_on):
        if solo_on:
            if self.auto_session_init or self.emergency_stopped or self.session_events:
                self._finalize_auto_session("Passaggio a modalità Solo da solare", wb_sess_kwh, wb_v, slider_amp)
            self._reset_auto_current(clear_emergency=True)
            self.cur_status_text = "Esclusa (modalità Solo da solare attiva)"
            return

        if not auto_on:
            if self.auto_session_init or self.emergency_stopped or self.session_events:
                self._finalize_auto_session("Gestione Automatica Corrente disattivata", wb_sess_kwh, wb_v, slider_amp)
                self._reset_auto_current(clear_emergency=True)
                self._save_state()
            self.cur_status_text = "Disattivata"
            return

        if not is_connected:
            if self.auto_session_init or self.emergency_stopped or self.session_events:
                log("Cavo scollegato: annullato stato gestione automatica / riavvio emergenza.")
                if self.emergency_stopped:
                    self.add_current_history(
                        f"{wb_v:.1f} V",
                        "Cavo scollegato durante attesa riavvio emergenza (15 min)",
                    )
                self._finalize_auto_session("Cavo scollegato", wb_sess_kwh, wb_v, slider_amp)
                self._reset_auto_current(clear_emergency=True)
                self._save_state()
            self.cur_status_text = "Attiva — in attesa collegamento cavo"
            return

        # Verifica interazione manuale utente fuori dalla finestra di grazia del daemon (15 s)
        outside_grace = (now - self.last_daemon_action_ts) > 15.0

        # ---- CASO A: In attesa di riavvio automatico dopo arresto < 190 V (attesa 15 min) ----
        if self.emergency_stopped:
            if outside_grace and (is_charging or (self.expected_amp is not None and slider_amp != self.expected_amp)):
                log("Interazione manuale rilevata dopo arresto <190 V: riavvio automatico annullato.")
                self.add_current_history(
                    f"{wb_v:.1f} V / {slider_amp} A",
                    "Interazione manuale: riavvio automatico dopo emergenza annullato",
                )
                self.manual_interaction = True
                self.emergency_stopped = False
                if is_charging:
                    self.init_amp = max(MIN_AMP, min(32, int(slider_amp)))
                    self.expected_amp = self.init_amp
                    self.auto_session_init = True
                    self.low_voltage_active = False
                    self.gradual_resume = False
                else:
                    self._finalize_auto_session("Interazione manuale dopo arresto emergenza", wb_sess_kwh, wb_v, slider_amp)
                    self._reset_auto_current(clear_emergency=True)
                self._save_state()
                return

            elapsed = now - self.emergency_stop_ts
            if wb_v >= RESUME_VOLTAGE_THRESHOLD:
                if self.resume_v_since is None:
                    self.resume_v_since = now
            else:
                self.resume_v_since = None

            stable_s = (now - self.resume_v_since) if self.resume_v_since else 0.0
            rem_wait = max(0, int(RESUME_WAIT_SEC - elapsed))
            rem_stab = max(0, int(RESUME_STABLE_SEC - stable_s)) if self.resume_v_since else RESUME_STABLE_SEC

            if elapsed >= RESUME_WAIT_SEC and self.resume_v_since is not None and stable_s >= RESUME_STABLE_SEC:
                log(f"Attesa 15 min completata (tensione {wb_v:.1f} V >= {RESUME_VOLTAGE_THRESHOLD:.0f} V): riavvio automatico da 10 A (target {self.init_amp} A).")
                self.set_charging_current(MIN_AMP)
                self.start_charging()
                self.emergency_stopped = False
                self.auto_session_init = True
                self.low_voltage_active = True
                self.gradual_resume = True
                self.voltage_at_drop = wb_v
                self.last_inc_ts = now
                self.last_dec_ts = now
                self.resume_v_since = None
                self._save_state()

                self.add_current_history(
                    f"{wb_v:.1f} V (a vuoto)",
                    f"Riavvio automatico dopo 15 min da 10 A (target {self.init_amp} A)",
                )
                self.notify_event(
                    f"Il gestore della Wallbox ha riavviato la ricarica a 10 Ampere dopo 15 minuti di attesa con tensione a {wb_v:.1f} Volt.",
                    details=f"Tensione a vuoto {wb_v:.1f} V. Riavvio dal minimo (10 A) con risalita graduale prevista fino a {self.init_amp} A.",
                    force=True,
                )
                self.cur_status_text = f"Riavviata a 10 A dopo 15 min (obiettivo {self.init_amp} A)"
            else:
                self.cur_status_text = (
                    f"Arresto emergenza (<190 V) — Rete {wb_v:.1f} V | "
                    f"riavvio a 10 A tra {rem_wait // 60}m {rem_wait % 60}s (stabilità ≥{int(RESUME_VOLTAGE_THRESHOLD)} V: {rem_stab}s)"
                )
            return

        # ---- CASO B: Cavo collegato ma non in carica ----
        if not is_charging:
            if self.auto_session_init:
                if (now - self.last_start_cmd_ts) <= 25.0:
                    self.cur_status_text = f"Avvio ricarica in corso a {self.expected_amp or MIN_AMP} A..."
                    return
                self._finalize_auto_session("Ricarica terminata", wb_sess_kwh, wb_v, slider_amp)
                self._reset_auto_current(clear_emergency=False)
                self._save_state()
            self.cur_status_text = f"Attiva — cavo collegato, in attesa avvio carica (Rete {wb_v:.1f} V)"
            return

        # ---- CASO C: Ricarica attiva ----
        cur_amp = max(MIN_AMP, min(32, int(slider_amp)))

        if not self.auto_session_init:
            self.init_amp = cur_amp
            self.init_voltage = wb_v if wb_v > 50 else 230.0
            self.expected_amp = cur_amp
            self.auto_session_init = True
            self.low_voltage_active = False
            self.gradual_resume = False
            self.high_v_since = None
            self.low_v_since = None
            self.emerg_v_since = None
            self.recov_220_since = None
            self.session_start_str = now_str("%d/%m/%Y %H:%M")
            self.session_events = []
            self.night_first_email_sent = False
            self.night_events_recorded = False
            self._save_state()
            log(f"Gestione Automatica agganciata: iniziale={self.init_amp} A, tensione={self.init_voltage:.1f} V")

        # Rilevamento modifica manuale dello slider da parte dell'utente durante la carica
        if outside_grace and self.expected_amp is not None and cur_amp != self.expected_amp:
            log(f"Modifica manuale rilevata ({self.expected_amp} A -> {cur_amp} A): aggiorno corrente iniziale.")
            prev_amp = self.expected_amp
            self.init_amp = cur_amp
            self.expected_amp = cur_amp
            self.low_voltage_active = False
            self.gradual_resume = False
            self.high_v_since = None
            self.low_v_since = None
            self.recov_220_since = None
            self.last_inc_ts = now
            if self.session_events:
                self.session_events.append({
                    "ts_str": now_str("%d/%m/%Y %H:%M:%S"),
                    "stato": f"{wb_v:.1f} V / {prev_amp} A",
                    "correzione": f"Modifica manuale corrente a {cur_amp} A (nuovo riferimento)",
                    "night": is_night_quiet_hours(),
                })
            self._save_state()

        if wb_v < 50.0:
            self.cur_status_text = f"In attesa lettura tensione valida (iniziale {self.init_amp} A)"
            return

        # PRIORITA 1: Arresto emergenza < 190 V con corrente a 10 A
        if wb_v < EMERG_VOLTAGE_THRESHOLD and cur_amp <= MIN_AMP:
            if self.emerg_v_since is None:
                self.emerg_v_since = now
            if (now - self.emerg_v_since) >= EMERG_STABLE_SEC:
                log(f"EMERGENZA: tensione {wb_v:.1f} V < 190 V a 10 A -> ARRESTO RICARICA (attesa 15 min)!")
                self.stop_charging()
                self.emergency_stopped = True
                self.emergency_stop_ts = now
                self.manual_interaction = False
                self.resume_v_since = None
                self.emerg_v_since = None
                self._save_state()

                self.add_current_history(
                    f"{wb_v:.1f} V / 10 A",
                    "Arresto emergenza per abbassamento anomalo voltaggio (<190 V) — riavvio tra 15 min",
                )
                self.notify_event(
                    f"Attenzione: il gestore della Wallbox ha arrestato la ricarica a causa di un abbassamento anomalo del voltaggio a {wb_v:.1f} Volt.",
                    details=f"Corrente era al minimo (10 A), tensione scesa a {wb_v:.1f} V. Riavvio automatico previsto dopo 15 minuti partendo da 10 A.",
                    force=True,
                )
                self.cur_status_text = f"Arresto emergenza ({wb_v:.1f} V < 190 V — attesa 15 min)"
            return
        else:
            self.emerg_v_since = None

        # PRIORITA 2: Riduzione corrente < 200 V
        if wb_v < DEC_VOLTAGE_THRESHOLD:
            self.high_v_since = None
            self.recov_220_since = None
            if self.low_v_since is None:
                self.low_v_since = now

            can_reduce = cur_amp > MIN_AMP and (self.init_amp > DEC_MIN_INIT_AMP or wb_v < 195.0)
            if can_reduce and (now - self.low_v_since) >= DEC_STABLE_SEC and (now - self.last_dec_ts) >= DEC_STEP_COOLDOWN_SEC:
                new_amp = max(MIN_AMP, cur_amp - 1)
                self.set_charging_current(new_amp)
                self.low_voltage_active = True
                self.gradual_resume = False
                self.voltage_at_drop = wb_v
                self.last_dec_ts = now
                self.last_inc_ts = now
                self._save_state()

                self.add_current_history(
                    f"{wb_v:.1f} V / {cur_amp} A",
                    f"Ridotta corrente a {new_amp} A (calo voltaggio <200 V)",
                )
                self.notify_event(
                    f"Il gestore della Wallbox ha ridotto la Corrente di ricarica portandola a {new_amp} Ampere a causa di un abbassamento del voltaggio pari a {wb_v:.1f} Volt.",
                    details=f"Corrente iniziale: {self.init_amp} A -> Nuova corrente: {new_amp} A | Voltaggio: {wb_v:.1f} V.",
                    force=False,
                )
            self.cur_status_text = f"Attiva (Iniz. {self.init_amp} A → {cur_amp} A | Rete {wb_v:.1f} V — calo tensione)"
            return
        else:
            self.low_v_since = None

        # PRIORITA 3: Recupero dopo riduzione o dopo riavvio emergenza
        if self.low_voltage_active:
            if cur_amp >= self.init_amp:
                self.low_voltage_active = False
                self.gradual_resume = False
                self._save_state()
            else:
                wait_ok = (now - self.last_inc_ts) >= INC_COOLDOWN_SEC

                # Caso 3A: Risalita graduale dopo riavvio emergenza (<190 V)
                if self.gradual_resume:
                    if wait_ok and wb_v >= 205.0:
                        new_amp = min(self.init_amp, cur_amp + 1)
                        self.set_charging_current(new_amp)
                        self.last_inc_ts = now
                        self.voltage_at_drop = wb_v
                        if new_amp >= self.init_amp:
                            self.low_voltage_active = False
                            self.gradual_resume = False
                        self._save_state()
                        self.add_current_history(
                            f"{wb_v:.1f} V / {cur_amp} A",
                            f"Risalita graduale a {new_amp} A (target {self.init_amp} A)",
                        )
                    self.cur_status_text = f"Risalita graduale ({cur_amp} A → {self.init_amp} A | Rete {wb_v:.1f} V)"
                    return

                # Caso 3B: Tensione >= 220 V -> riporta al valore iniziale
                if wb_v >= RECOV_FULL_VOLTAGE:
                    if self.recov_220_since is None:
                        self.recov_220_since = now
                    if wait_ok and (now - self.recov_220_since) >= RECOV_FULL_STABLE_SEC:
                        new_amp = self.init_amp
                        self.set_charging_current(new_amp)
                        self.low_voltage_active = False
                        self.last_inc_ts = now
                        self.recov_220_since = None
                        self._save_state()
                        self.add_current_history(
                            f"{wb_v:.1f} V / {cur_amp} A",
                            f"Ripristinata corrente iniziale a {new_amp} A (≥220 V)",
                        )
                        self.notify_event(
                            f"Il gestore della Wallbox ha incrementato la Corrente di ricarica portandola a {new_amp} Ampere.",
                            details=f"Tensione risalita a {wb_v:.1f} V (>= 220 V): ripristinato valore iniziale {new_amp} A.",
                            force=False,
                        )
                    self.cur_status_text = f"Recupero tensione ({cur_amp} A → {self.init_amp} A | Rete {wb_v:.1f} V)"
                    return
                else:
                    self.recov_220_since = None

                # Caso 3C: Risalita >= +5 V rispetto al minimo -> +1 A ogni 3 min
                if wait_ok and wb_v >= (self.voltage_at_drop + RECOV_RISE_DELTA_V):
                    new_amp = min(self.init_amp, cur_amp + 1)
                    self.set_charging_current(new_amp)
                    self.voltage_at_drop = wb_v
                    self.last_inc_ts = now
                    if new_amp >= self.init_amp:
                        self.low_voltage_active = False
                    self._save_state()
                    self.add_current_history(
                        f"{wb_v:.1f} V / {cur_amp} A",
                        f"Incrementata corrente a {new_amp} A (tensione risalita ≥+5 V)",
                    )
                    self.notify_event(
                        f"Il gestore della Wallbox ha incrementato la Corrente di ricarica portandola a {new_amp} Ampere.",
                        details=f"Recupero +5 V: tensione a {wb_v:.1f} V, corrente portata a {new_amp} A.",
                        force=False,
                    )

                self.cur_status_text = f"In recupero ({cur_amp} A / iniz. {self.init_amp} A | Rete {wb_v:.1f} V)"
                return

        # PRIORITA 4: Incremento autonomo sopra 225 V (max +3 A, max 24 A, attesa 3 min)
        max_target = min(self.init_amp + INC_MAX_DELTA, INC_MAX_AMP)
        if self.init_amp < INC_MAX_AMP and cur_amp < max_target and wb_v > INC_VOLTAGE_THRESHOLD:
            if self.high_v_since is None:
                self.high_v_since = now
            if (now - self.high_v_since) >= INC_STABLE_SEC and (now - self.last_inc_ts) >= INC_COOLDOWN_SEC:
                new_amp = min(max_target, cur_amp + 1)
                self.set_charging_current(new_amp)
                self.last_inc_ts = now
                self.high_v_since = now
                self._save_state()

                self.add_current_history(
                    f"{wb_v:.1f} V / {cur_amp} A (iniz. {self.init_amp} A)",
                    f"Incrementata corrente a {new_amp} A (>225 V)",
                )
                self.notify_event(
                    f"Il gestore della Wallbox ha incrementato la Corrente di ricarica portandola a {new_amp} Ampere.",
                    details=f"Tensione stabile > 225 V ({wb_v:.1f} V). Iniziale: {self.init_amp} A -> Nuova: {new_amp} A (max {max_target} A).",
                    force=False,
                )
            rem = max(0, int(INC_STABLE_SEC - (now - self.high_v_since)))
            self.cur_status_text = f"Attiva ({cur_amp} A / iniz. {self.init_amp} A | Rete {wb_v:.1f} V — +1 A tra {rem}s)"
        else:
            if wb_v <= INC_VOLTAGE_THRESHOLD:
                self.high_v_since = None
            self.cur_status_text = f"Attiva ({cur_amp} A / iniz. {self.init_amp} A | Rete {wb_v:.1f} V — stabile)"

    # ---------------- LOGICA RICARICA FOTOVOLTAICO ----------------

    def _finalize_solar_session(self, reason=""):
        if not self.active_solar_session:
            return
        sess = self.active_solar_session
        sess["stop_str"] = now_str("%d/%m/%Y %H:%M")
        self._upsert_solar_history_entry(sess)
        log(
            f"Sessione Solo da solare conclusa ({reason}): avvio {sess['start_str']} "
            f"({sess['start_power_w']} W), caricati {sess['kwh']:.2f} kWh, stop {sess['stop_str']}"
        )
        self.active_solar_session = None
        self._save_state()

    def _step_solar(
        self,
        now,
        is_connected,
        is_charging,
        solar_w,
        wb_v,
        wb_i_real,
        slider_amp,
        wb_sess_kwh,
        wb_tot_kwh,
        fv_ss_on,
        fv_start_w,
        fv_start_amp,
        fv_stop_w,
        fv_solo_on,
        fv_solo_w,
    ):
        # 1. Cavo scollegato -> spegni entrambi i pulsanti FV e chiudi eventuale sessione
        if not is_connected:
            if self.active_solar_session:
                self._finalize_solar_session("cavo scollegato")
            if fv_solo_on:
                self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_FV_SOLO_ON})
            if fv_ss_on:
                self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_FV_SS_ON})
            self.fv_ss_start_since = None
            self.fv_ss_stop_since = None
            self.solo_start_since = None
            self.solo_stop_since = None
            self.sol_status_text = "Cavo scollegato"
            return

        # 2. Modalita Solo da solare
        if fv_solo_on:
            stop_thresh = max(0.0, fv_solo_w - SOLAR_DROP_HYSTERESIS_W)

            if not is_charging:
                if self.active_solar_session:
                    self._finalize_solar_session("carica arrestata")
                self.solo_stop_since = None

                if solar_w >= fv_solo_w:
                    if self.solo_start_since is None:
                        self.solo_start_since = now
                    if (now - self.solo_start_since) >= SOLAR_START_STABLE_SEC:
                        log(f"Solo da solare: potenza {solar_w:.0f} W >= {fv_solo_w:.0f} W -> Avvio a 10 A")
                        self.set_charging_current(SOLAR_MIN_AMP)
                        self.start_charging()
                        self.last_solo_mod_ts = now
                        self.solo_start_since = None
                        self.active_solar_session = {
                            "id": f"sol_{int(now)}",
                            "start_str": now_str("%d/%m/%Y %H:%M"),
                            "start_power_w": int(round(solar_w)),
                            "start_session_kwh": wb_sess_kwh,
                            "start_total_kwh": wb_tot_kwh,
                            "integrated_kwh": 0.0,
                            "last_energy_ts": now,
                            "kwh": 0.0,
                            "stop_str": "In corso...",
                        }
                        self._upsert_solar_history_entry(self.active_solar_session)
                        self._save_state()
                    self.sol_status_text = f"Avvio imminente ({solar_w:.0f} W ≥ {fv_solo_w:.0f} W)"
                else:
                    self.solo_start_since = None
                    self.sol_status_text = f"In attesa di ≥ {int(fv_solo_w)} W (attuale: {int(solar_w)} W)"
            else:
                # Carica attiva in Solo da solare
                self.solo_start_since = None
                if not self.active_solar_session:
                    self.active_solar_session = {
                        "id": f"sol_{int(now)}",
                        "start_str": now_str("%d/%m/%Y %H:%M"),
                        "start_power_w": int(round(solar_w)),
                        "start_session_kwh": wb_sess_kwh,
                        "start_total_kwh": wb_tot_kwh,
                        "integrated_kwh": 0.0,
                        "last_energy_ts": now,
                        "kwh": 0.0,
                        "stop_str": "In corso...",
                    }
                    self._upsert_solar_history_entry(self.active_solar_session)

                sess = self.active_solar_session
                dt = max(0.0, min(60.0, now - float(sess.get("last_energy_ts", now))))
                sess["last_energy_ts"] = now
                if wb_v > 50 and wb_i_real > 0:
                    sess["integrated_kwh"] = float(sess.get("integrated_kwh", 0.0)) + (wb_v * wb_i_real * dt) / 3600000.0
                if wb_sess_kwh < float(sess.get("start_session_kwh", 0.0)) - 0.05:
                    sess["start_session_kwh"] = 0.0
                delta_sess = max(0.0, wb_sess_kwh - float(sess.get("start_session_kwh", 0.0)))
                delta_tot = (
                    max(0.0, wb_tot_kwh - float(sess.get("start_total_kwh", wb_tot_kwh)))
                    if wb_tot_kwh >= float(sess.get("start_total_kwh", wb_tot_kwh))
                    else 0.0
                )
                new_kwh = round(max(delta_sess, delta_tot, float(sess.get("integrated_kwh", 0.0))), 2)
                if abs(new_kwh - float(sess.get("kwh", 0.0))) >= 0.05:
                    sess["kwh"] = new_kwh
                    self._upsert_solar_history_entry(sess)
                else:
                    sess["kwh"] = new_kwh

                # Controllo arresto anti-nuvole: potenza < (soglia - 500 W) per 2.5 minuti
                if solar_w < stop_thresh:
                    if self.solo_stop_since is None:
                        self.solo_stop_since = now
                    rem = max(0, int(SOLAR_STOP_STABLE_SEC - (now - self.solo_stop_since)))
                    if (now - self.solo_stop_since) >= SOLAR_STOP_STABLE_SEC:
                        log(f"Solo da solare: potenza {solar_w:.0f} W < {stop_thresh:.0f} W per 2.5 min -> Arresto ricarica")
                        self.stop_charging()
                        self._finalize_solar_session(f"solare < {int(stop_thresh)} W")
                        self.solo_stop_since = None
                        self.sol_status_text = f"Arrestata (solare < {int(stop_thresh)} W)"
                        return
                    self.sol_status_text = f"Nuvola ({int(solar_w)} W < {int(stop_thresh)} W) — arresto tra {rem}s"
                    return
                else:
                    self.solo_stop_since = None

                # Modulazione dinamica Ampere: Potenza Solare / 230 V (10..24 A)
                target_amp = max(SOLAR_MIN_AMP, min(SOLAR_MAX_AMP, int(round(solar_w / 230.0))))
                cur_amp = max(MIN_AMP, min(32, int(slider_amp)))
                if target_amp != cur_amp and (now - self.last_solo_mod_ts) >= SOLAR_MOD_COOLDOWN_SEC:
                    step = max(-2, min(2, target_amp - cur_amp))
                    next_amp = max(SOLAR_MIN_AMP, min(SOLAR_MAX_AMP, cur_amp + step))
                    log(f"Solo da solare: modulazione {cur_amp} A -> {next_amp} A (target {target_amp} A, solare {solar_w:.0f} W)")
                    self.set_charging_current(next_amp)
                    self.last_solo_mod_ts = now
                self.sol_status_text = (
                    f"In carica a {cur_amp} A (Solare {int(solar_w)} W | Stop < {int(stop_thresh)} W | "
                    f"{sess['kwh']:.2f} kWh)"
                )
            return

        # Se Solo da solare e' appena stato spento dall'utente mentre era in corso una sessione
        if self.active_solar_session:
            if is_charging:
                self.stop_charging()
            self._finalize_solar_session("disattivato dall'utente")
        self.solo_start_since = None
        self.solo_stop_since = None
        self.sol_status_text = "Disattivata"

        # 3. Modalita Avvio/Arresto Solare a soglie fisse
        if fv_ss_on:
            if not is_charging:
                self.fv_ss_stop_since = None
                if solar_w >= fv_start_w:
                    if self.fv_ss_start_since is None:
                        self.fv_ss_start_since = now
                    if (now - self.fv_ss_start_since) >= SOLAR_START_STABLE_SEC:
                        amp = max(MIN_AMP, min(32, int(fv_start_amp)))
                        log(f"Avvio/Arresto Solare: {solar_w:.0f} W >= {fv_start_w:.0f} W -> Avvio a {amp} A")
                        self.set_charging_current(amp)
                        self.start_charging()
                        self.fv_ss_start_since = None
                else:
                    self.fv_ss_start_since = None
            else:
                self.fv_ss_start_since = None
                if solar_w <= fv_stop_w:
                    if self.fv_ss_stop_since is None:
                        self.fv_ss_stop_since = now
                    if (now - self.fv_ss_stop_since) >= SOLAR_STOP_STABLE_SEC:
                        log(f"Avvio/Arresto Solare: {solar_w:.0f} W <= {fv_stop_w:.0f} W per 2.5 min -> Arresto ricarica")
                        self.stop_charging()
                        self.fv_ss_stop_since = None
                else:
                    self.fv_ss_stop_since = None
        else:
            self.fv_ss_start_since = None
            self.fv_ss_stop_since = None

    # ---------------- LOOP PRINCIPALE ----------------

    def run(self):
        log("Avvio wallbox_manager.py...")
        threading.Thread(target=self._mqtt_listener_loop, daemon=True).start()
        self.publish_current_history(force=True)
        self.publish_solar_history(force=True)

        while self.running:
            try:
                states = self.ha_get_states()
                if states:
                    now = time.time()
                    cavo = parse_str(states, ENT_CAVO, "Scollegato")
                    wb_sw = parse_str(states, ENT_WB_SWITCH, "off")
                    wb_v = parse_float(states, ENT_WB_VOLTAGE, 0.0)
                    wb_i_real = parse_float(states, ENT_WB_CURRENT_REAL, 0.0)
                    slider_amp = int(round(parse_float(states, ENT_SLIDER_AMP, 16.0)))
                    wb_sess_kwh = parse_float(states, ENT_WB_SESSION_KWH, 0.0)
                    wb_tot_kwh = parse_float(states, ENT_WB_TOTAL_KWH, 0.0)
                    solar_w = parse_float(states, ENT_SOLAR_W, 0.0)

                    auto_on = parse_str(states, ENT_AUTO_CUR, "off") == "on"
                    fv_ss_on = parse_str(states, ENT_FV_SS_ON, "off") == "on"
                    fv_solo_on = parse_str(states, ENT_FV_SOLO_ON, "off") == "on"

                    fv_start_w = parse_float(states, ENT_FV_START_W, 1500.0)
                    fv_start_amp = int(round(parse_float(states, ENT_FV_START_AMP, 10.0)))
                    fv_stop_w = parse_float(states, ENT_FV_STOP_W, 500.0)
                    fv_solo_w = parse_float(states, ENT_FV_SOLO_W, 1500.0)

                    is_connected = cavo in ("Collegato", "In carica")
                    is_charging = (cavo == "In carica") or (wb_sw == "on")

                    # Mutua esclusione pulita:
                    # - Solo da solare esclude sempre Gestione Automatica Corrente (Punto 9)
                    # - Tra Solo da solare e Avvio/Arresto vince l'ultimo attivato
                    if fv_solo_on and auto_on:
                        log("Solo da solare attivo -> disattivo Gestione Automatica Corrente (mutua esclusione).")
                        self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_AUTO_CUR})
                        auto_on = False

                    if fv_solo_on and fv_ss_on:
                        if not self.prev_fv_solo_on:
                            self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_FV_SS_ON})
                            fv_ss_on = False
                        elif not self.prev_fv_ss_on:
                            self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_FV_SOLO_ON})
                            fv_solo_on = False
                        else:
                            self.ha_call_service("input_boolean", "turn_off", {"entity_id": ENT_FV_SS_ON})
                            fv_ss_on = False

                    self.prev_fv_solo_on = fv_solo_on
                    self.prev_fv_ss_on = fv_ss_on
                    self.prev_auto_cur_on = auto_on

                    self._step_auto_current(
                        now, cavo, is_connected, is_charging, wb_v, slider_amp, wb_sess_kwh, auto_on, fv_solo_on
                    )
                    self._step_solar(
                        now,
                        is_connected,
                        is_charging,
                        solar_w,
                        wb_v,
                        wb_i_real,
                        slider_amp,
                        wb_sess_kwh,
                        wb_tot_kwh,
                        fv_ss_on,
                        fv_start_w,
                        fv_start_amp,
                        fv_stop_w,
                        fv_solo_on,
                        fv_solo_w,
                    )

                    self.publish_current_history(force=False)
                    self.publish_solar_history(force=False)
            except Exception as e:
                log(f"Eccezione nel ciclo principale: {e}")

            time.sleep(POLL_SEC)


def main():
    mgr = WallboxManager()

    def _stop(signum, frame):
        log(f"Ricevuto segnale {signum}, arresto pulito...")
        mgr.running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    mgr.run()


if __name__ == "__main__":
    main()
