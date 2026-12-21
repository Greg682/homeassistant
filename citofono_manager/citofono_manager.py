#!/usr/bin/env python3
"""
Gestore Videocitofono TMEZON MZ-IP-V1026TW per Home Assistant.
- Intercetta gli eventi Tuya in tempo reale:
  * Campanello (event.soggiorno_videocitofono_doorbell_picture) -> "Hanno suonato al cancello"
  * Movimento (event.soggiorno_videocitofono_doorbell_message) -> "C'è qualcuno al cancello"
- Invia annunci vocali personalizzati a tutti gli Echo online (script.annuncio_alexa_wallbox).
- Apre automaticamente il video live su Echo Show di Gregorio (Soggiorno) e Pallade (Cucina)
  tramite script.mostra_citofono_echo_show (alexa_devices.send_text_command).
- Registra automaticamente foto (.jpg) e clip video MP4 (20 s) in /opt/homeassistant/www/citofono_archivio/
  con archivio consultabile e cancellabile (singolo o totale) dalla plancia Videocitofono.
"""

import json
import os
import signal
import subprocess
import threading
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Rome")
HA_URL = "http://127.0.0.1:8123"
HA_ENV_FILE = "/opt/homeassistant/alexa_bridge.env"
ARCHIVE_DIR_HOST = "/opt/homeassistant/www/citofono_archivio"
ARCHIVE_DIR_HA = "/config/www/citofono_archivio"
INDEX_FILE = os.path.join(ARCHIVE_DIR_HOST, "index.json")
LOG_FILE = "/var/log/citofono_manager.log"

MQTT_HOST = "127.0.0.1"
TOPIC_STATUS = "citofono/manager/status"
TOPIC_CMD = "citofono/manager/command"

ENT_CAMERA = "camera.soggiorno_videocitofono"
ENT_EV_PIC = "event.soggiorno_videocitofono_doorbell_picture"
ENT_EV_MSG = "event.soggiorno_videocitofono_doorbell_message"

ENT_OPT_ANNOUNCE = "input_boolean.citofono_annunci_attivi"
ENT_OPT_ECHOSHOW = "input_boolean.citofono_video_echo_attivo"
ENT_OPT_RECORD = "input_boolean.citofono_registrazione_attiva"

POLL_SEC = 2
MOTION_COOLDOWN_SEC = 35
RING_COOLDOWN_SEC = 15
RECORD_DURATION_SEC = 20
MAX_CLIPS = 50
QUIET_START_HOUR = 22  # Dalle 22:00 alle 08:00: solo registrazione su movimento (nessun audio/Echo Show)
QUIET_END_HOUR = 8


def is_quiet_hours(dt):
    return dt.hour >= QUIET_START_HOUR or dt.hour < QUIET_END_HOUR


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


class CitofonoManager:
    def __init__(self):
        self.running = True
        self.lock = threading.Lock()
        self.ha_token = ""
        self.items = []
        self.rev = int(time.time())
        self.last_event_text = "Nessun evento recente"

        self.prev_pic_state = None
        self.prev_msg_state = None
        self.last_ring_ts = 0.0
        self.last_motion_ts = 0.0
        self.recording_busy = False

        os.makedirs(ARCHIVE_DIR_HOST, exist_ok=True)
        self._load_index()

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

    def ha_call_service(self, domain, service, payload, timeout=35):
        tok = self._get_token()
        if not tok:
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
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp.read()
                return True
        except Exception as e:
            log(f"Errore chiamata HA {domain}.{service}: {e}")
            return False

    # ---------------- ARCHIVIO & MQTT ----------------

    def _load_index(self):
        if os.path.exists(INDEX_FILE):
            try:
                with open(INDEX_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    # Rimuove eventuali voci orfane senza file e resetta flag recording rimasti appesi
                    cleaned = []
                    for it in data:
                        it["recording"] = False
                        mp4_ok = it.get("mp4") and os.path.exists(os.path.join(ARCHIVE_DIR_HOST, it["mp4"]))
                        jpg_ok = it.get("jpg") and os.path.exists(os.path.join(ARCHIVE_DIR_HOST, it["jpg"]))
                        if not mp4_ok:
                            it["mp4"] = ""
                        if not jpg_ok:
                            it["jpg"] = ""
                        if mp4_ok or jpg_ok:
                            cleaned.append(it)
                    self.items = cleaned[:MAX_CLIPS]
            except Exception as e:
                log(f"Errore caricamento index.json: {e}")
                self.items = []
        self._save_index_and_publish()

    def _save_index_and_publish(self):
        with self.lock:
            # Mantiene al massimo MAX_CLIPS eliminando i più vecchi dal disco
            if len(self.items) > MAX_CLIPS:
                overflow = self.items[MAX_CLIPS:]
                self.items = self.items[:MAX_CLIPS]
                for old in overflow:
                    self._remove_files(old)
            self.rev = int(time.time() * 1000)
            tmp = INDEX_FILE + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.items, f, ensure_ascii=False, indent=2)
                os.replace(tmp, INDEX_FILE)
            except Exception as e:
                log(f"Errore salvataggio index.json: {e}")

            payload = {
                "count": len(self.items),
                "rev": self.rev,
                "last_event": self.last_event_text,
            }
        try:
            subprocess.run(
                [
                    "/usr/bin/mosquitto_pub",
                    "-h",
                    MQTT_HOST,
                    "-t",
                    TOPIC_STATUS,
                    "-r",
                    "-m",
                    json.dumps(payload, ensure_ascii=False),
                ],
                check=False,
                timeout=5,
            )
        except Exception as e:
            log(f"Errore MQTT publish {TOPIC_STATUS}: {e}")

    def _remove_files(self, item):
        for k in ("mp4", "jpg"):
            fn = item.get(k)
            if fn:
                p = os.path.join(ARCHIVE_DIR_HOST, fn)
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except Exception:
                    pass

    def delete_one(self, item_id):
        removed = False
        with self.lock:
            keep = []
            for it in self.items:
                if it.get("id") == item_id:
                    self._remove_files(it)
                    removed = True
                else:
                    keep.append(it)
            self.items = keep
        if removed:
            log(f"Eliminata registrazione {item_id}")
        self._save_index_and_publish()

    def clear_all(self):
        with self.lock:
            for it in self.items:
                self._remove_files(it)
            self.items = []
        # Pulisce anche eventuali file residui nella cartella archivio
        try:
            for fn in os.listdir(ARCHIVE_DIR_HOST):
                if fn.endswith((".mp4", ".jpg")):
                    os.remove(os.path.join(ARCHIVE_DIR_HOST, fn))
        except Exception:
            pass
        log("Archivio videocitofono svuotato completamente.")
        self._save_index_and_publish()

    # ---------------- GESTIONE EVENTO (MOVIMENTO / CAMPANELLO) ----------------

    def handle_event(self, kind, states=None, is_test=False):
        """
        kind: 'ring' (campanello) o 'motion' (movimento senza suonare)
        """
        now_dt = datetime.now(TZ)
        ts_label = now_dt.strftime("%d/%m/%Y %H:%M:%S")
        clip_id = f"{kind}_{now_dt.strftime('%Y%m%d_%H%M%S')}"

        if states is None:
            states = self.ha_get_states() or {}

        do_announce = states.get(ENT_OPT_ANNOUNCE, {}).get("state", "on") != "off"
        do_echoshow = states.get(ENT_OPT_ECHOSHOW, {}).get("state", "on") != "off"
        do_record = states.get(ENT_OPT_RECORD, {}).get("state", "on") != "off"

        quiet_motion = (kind == "motion") and (not is_test) and is_quiet_hours(now_dt)
        if quiet_motion:
            do_announce = False
            do_echoshow = False

        phrase = "Hanno suonato al cancello" if kind == "ring" else "C'è qualcuno al cancello"
        tipo_lbl = "Campanello" if kind == "ring" else "Movimento"
        self.last_event_text = f"{tipo_lbl}{' (silenzioso)' if quiet_motion else ''} — {ts_label}"
        log(
            f"EVENTO {tipo_lbl.upper()} rilevato -> frase='{phrase}' "
            f"(notte_silenziosa={quiet_motion}, annunci={do_announce}, echoshow={do_echoshow}, rec={do_record})"
        )

        # 1. Annuncio vocale su tutti gli Echo online
        if do_announce:
            threading.Thread(
                target=self.ha_call_service,
                args=("script", "annuncio_alexa_wallbox", {"messaggio": phrase}),
                daemon=True,
            ).start()

        # 2. Apertura video automatica su Echo Show di Gregorio + Pallade
        if do_echoshow:
            threading.Thread(
                target=self.ha_call_service,
                args=("script", "mostra_citofono_echo_show", {}),
                daemon=True,
            ).start()

        # 3. Registrazione snapshot + clip video MP4 in archivio
        if do_record:
            threading.Thread(
                target=self._record_clip_worker,
                args=(clip_id, kind, ts_label),
                daemon=True,
            ).start()
        else:
            self._save_index_and_publish()

    def _record_clip_worker(self, clip_id, kind, ts_label):
        if self.recording_busy:
            log(f"Registrazione già in corso, salto clip sovrapposta ({clip_id}).")
            return
        self.recording_busy = True
        jpg_name = f"{clip_id}.jpg"
        mp4_name = f"{clip_id}.mp4"
        jpg_ha = f"{ARCHIVE_DIR_HA}/{jpg_name}"
        mp4_ha = f"{ARCHIVE_DIR_HA}/{mp4_name}"
        jpg_host = os.path.join(ARCHIVE_DIR_HOST, jpg_name)
        mp4_host = os.path.join(ARCHIVE_DIR_HOST, mp4_name)

        entry = {
            "id": clip_id,
            "kind": kind,
            "ts_str": ts_label,
            "jpg": "",
            "mp4": "",
            "recording": True,
        }
        with self.lock:
            self.items.insert(0, entry)
        self._save_index_and_publish()

        try:
            # Scatto istantanea immediato
            ok_snap = self.ha_call_service(
                "camera",
                "snapshot",
                {"entity_id": ENT_CAMERA, "filename": jpg_ha},
                timeout=20,
            )
            if ok_snap and os.path.exists(jpg_host) and os.path.getsize(jpg_host) > 0:
                entry["jpg"] = jpg_name
                self._save_index_and_publish()
                log(f"Snapshot salvato: {jpg_name}")

            # Registrazione clip MP4 (20 s)
            ok_rec = self.ha_call_service(
                "camera",
                "record",
                {
                    "entity_id": ENT_CAMERA,
                    "filename": mp4_ha,
                    "duration": RECORD_DURATION_SEC,
                    "lookback": 2,
                },
                timeout=RECORD_DURATION_SEC + 25,
            )
            # Attesa finalizzazione file mp4 da ffmpeg (max 25 s)
            for _ in range(25):
                if os.path.exists(mp4_host) and os.path.getsize(mp4_host) > 10000:
                    time.sleep(2)
                    break
                time.sleep(1)

            if ok_rec and os.path.exists(mp4_host) and os.path.getsize(mp4_host) > 1000:
                entry["mp4"] = mp4_name
                log(f"Clip video salvata: {mp4_name} ({os.path.getsize(mp4_host)} bytes)")
            else:
                log(f"ATTENZIONE: clip video non creata o vuota per {clip_id} (ok_rec={ok_rec})")

        except Exception as e:
            log(f"Errore durante registrazione {clip_id}: {e}")
        finally:
            entry["recording"] = False
            # Se né foto né video sono riusciti, rimuovi la voce vuota
            if not entry["jpg"] and not entry["mp4"]:
                with self.lock:
                    self.items = [it for it in self.items if it.get("id") != clip_id]
            self._save_index_and_publish()
            self.recording_busy = False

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
                    cmd = line.strip()
                    if not cmd:
                        continue
                    log(f"Comando MQTT ricevuto: {cmd}")
                    if cmd == "CLEAR_ALL":
                        self.clear_all()
                    elif cmd.startswith("DELETE:"):
                        self.delete_one(cmd.split(":", 1)[1].strip())
                    elif cmd == "TEST_MOTION":
                        self.handle_event("motion", is_test=True)
                    elif cmd == "TEST_RING":
                        self.handle_event("ring", is_test=True)
                proc.wait()
            except Exception as e:
                log(f"Errore MQTT listener: {e}")
            time.sleep(3)

    # ---------------- LOOP MONITORAGGIO EVENTI ----------------

    def run(self):
        log("Avvio citofono_manager.py...")
        threading.Thread(target=self._mqtt_listener_loop, daemon=True).start()

        while self.running:
            try:
                states = self.ha_get_states()
                if states:
                    now = time.time()
                    pic_obj = states.get(ENT_EV_PIC, {})
                    msg_obj = states.get(ENT_EV_MSG, {})
                    pic_st = pic_obj.get("state")
                    msg_st = msg_obj.get("state")

                    # Prima lettura all'avvio: salva stato iniziale senza far scattare falsi eventi
                    if self.prev_pic_state is None and self.prev_msg_state is None:
                        self.prev_pic_state = pic_st
                        self.prev_msg_state = msg_st
                        log(f"Stato iniziale agganciato: pic={pic_st}, msg={msg_st}")
                    else:
                        pic_changed = (
                            pic_st not in (None, "unknown", "unavailable")
                            and pic_st != self.prev_pic_state
                        )
                        msg_changed = (
                            msg_st not in (None, "unknown", "unavailable")
                            and msg_st != self.prev_msg_state
                        )
                        self.prev_pic_state = pic_st
                        self.prev_msg_state = msg_st

                        if pic_changed:
                            if (now - self.last_ring_ts) >= RING_COOLDOWN_SEC:
                                self.last_ring_ts = now
                                self.last_motion_ts = now
                                self.handle_event("ring", states)
                        elif msg_changed:
                            # Controlla se negli attributi il messaggio indica campanello o movimento
                            attrs = msg_obj.get("attributes", {})
                            raw_msg = json.dumps(attrs, ensure_ascii=False).lower()
                            log(f"Evento doorbell_message rilevato: attrs={raw_msg}")
                            if any(k in raw_msg for k in ("ipc_doorbell", "doorbell_ring", "call")):
                                if (now - self.last_ring_ts) >= RING_COOLDOWN_SEC:
                                    self.last_ring_ts = now
                                    self.last_motion_ts = now
                                    self.handle_event("ring", states)
                            else:
                                # Attende 1,5 s per vedere se arriva anche doorbell_picture (campanello)
                                time.sleep(1.5)
                                states2 = self.ha_get_states() or states
                                pic_st2 = states2.get(ENT_EV_PIC, {}).get("state")
                                if pic_st2 not in (None, "unknown", "unavailable") and pic_st2 != self.prev_pic_state:
                                    self.prev_pic_state = pic_st2
                                    if (now - self.last_ring_ts) >= RING_COOLDOWN_SEC:
                                        self.last_ring_ts = now
                                        self.last_motion_ts = now
                                        self.handle_event("ring", states2)
                                elif (now - self.last_motion_ts) >= MOTION_COOLDOWN_SEC:
                                    self.last_motion_ts = now
                                    self.handle_event("motion", states2)
            except Exception as e:
                log(f"Eccezione nel loop citofono: {e}")

            time.sleep(POLL_SEC)


def main():
    mgr = CitofonoManager()

    def _stop(signum, frame):
        log(f"Ricevuto segnale {signum}, arresto pulito...")
        mgr.running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    mgr.run()


if __name__ == "__main__":
    main()
