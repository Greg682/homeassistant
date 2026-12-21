#!/usr/bin/env python3
"""
Demone coordinato per SMA Sunny Boy 3600TL-21 su Debian 12:
1. Polling adattivo in base alla tensione di rete AC (UAC1):
   - UAC1 < 240 V          -> ogni 5 minuti (300 s)
   - 240 V <= UAC1 <= 248 V -> ogni 2 minuti (120 s)
   - UAC1 > 248 V          -> ogni 1 minuto (60 s)
   (Fuori dalla fascia solare alba-30m .. tramonto+30m va in standby notturno)
2. Ascolta il pulsante MQTT "Sincronizza storico" (topic sbfspot/command/sync)
   e avvia immediatamente sunnyboy_sync_gaps.py --manual con lock esclusivo BT.
3. Esegue il recupero automatico settimanale ogni Domenica alle 23:00.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Rome")
SBFSPOT_BIN = "/usr/local/bin/sbfspot.3/SBFspot"
SYNC_SCRIPT = "/opt/homeassistant/sunnyboy_sync_gaps.py"
MQTT_HOST = "127.0.0.1"
TOPIC_CMD_SYNC = "sbfspot/command/sync"
TOPIC_DATA = "sbfspot/sunnyboy"
TOPIC_POLL_INTERVAL = "sbfspot/poll_interval"

bt_lock = threading.Lock()
wake_event = threading.Event()
manual_sync_requested = threading.Event()
last_weekly_date = None


def log(msg):
    print(f"[sunnyboy-daemon {datetime.now(TZ).strftime('%d/%m %H:%M:%S')}] {msg}", flush=True)


def mqtt_pub(topic, message):
    try:
        subprocess.run(
            ["/usr/bin/mosquitto_pub", "-h", MQTT_HOST, "-t", topic, "-r", "-m", str(message)],
            check=False,
            timeout=5,
        )
    except Exception:
        pass


def mqtt_read_latest_uac():
    """Legge l'ultimo payload retained su sbfspot/sunnyboy per ottenere UAC1."""
    try:
        r = subprocess.run(
            ["/usr/bin/mosquitto_sub", "-h", MQTT_HOST, "-t", TOPIC_DATA, "-C", "1", "-W", "2"],
            capture_output=True,
            text=True,
            timeout=4,
        )
        txt = (r.stdout or "").strip()
        if txt:
            data = json.loads(txt)
            return float(data.get("UAC1", 0.0)), float(data.get("PACTot", 0.0))
    except Exception:
        pass
    return 0.0, 0.0


def run_live_poll():
    """Esegue una lettura SBFspot (rispetta alba/tramonto di SBFspot.cfg)."""
    with bt_lock:
        try:
            r = subprocess.run(
                [SBFSPOT_BIN, "-v", "-nocsv", "-mqtt", "-nosql"],
                capture_output=True,
                text=True,
                timeout=90,
            )
            out = (r.stdout or "") + (r.stderr or "")
            if "It's dark" in out or "sleeping" in out.lower() or "sunset" in out.lower() and "Connecting to" not in out:
                return "night", 0.0, 0.0
            if "Logon OK" in out or "MQTT: Publishing" in out:
                uac, pac = mqtt_read_latest_uac()
                # Estrai eventuale UAC1 direttamente dall'output se MQTT in ritardo
                m = re.search(r'"UAC1":\s*([0-9.]+)', out)
                if m:
                    uac = float(m.group(1))
                return "ok", uac, pac
            return "err", 0.0, 0.0
        except Exception as e:
            log(f"Errore poll SBFspot: {e}")
            return "err", 0.0, 0.0


def run_sync(manual=False):
    mode = "--manual" if manual else ""
    cmd = ["/usr/bin/python3", SYNC_SCRIPT] + ([mode] if mode else [])
    log(f"Avvio sincronizzazione storico ({'manuale' if manual else 'settimanale'})...")
    with bt_lock:
        try:
            subprocess.run(cmd, check=False, timeout=300)
        except Exception as e:
            log(f"Errore esecuzione sync script: {e}")


def mqtt_command_listener():
    """Thread dedicato in ascolto permanente del pulsante 'Sincronizza storico'."""
    while True:
        try:
            proc = subprocess.Popen(
                ["/usr/bin/mosquitto_sub", "-h", MQTT_HOST, "-t", TOPIC_CMD_SYNC],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
            for line in proc.stdout:
                cmd = line.strip()
                if cmd:
                    log(f"Ricevuto comando MQTT su {TOPIC_CMD_SYNC}: {cmd}")
                    manual_sync_requested.set()
                    wake_event.set()
            proc.wait()
        except Exception as e:
            log(f"Listener MQTT disconnesso ({e}), riconnessione tra 5s...")
        time.sleep(5)


def compute_interval(status, uac):
    if status == "night":
        return 300, "Standby notturno (5 min)"
    if status == "err":
        return 300, "5 min (attesa BT)"
    if uac > 248.0:
        return 60, f"1 min (alta tensione: {uac:.1f} V)"
    if uac >= 240.0:
        return 120, f"2 min (attenzione: {uac:.1f} V)"
    return 300, f"5 min (normale: {uac:.1f} V)"


def main():
    global last_weekly_date
    log("Avvio sunnyboy-daemon (polling dinamico voltaggio + pulsante sync + controllo domenicale 23:00)")

    listener = threading.Thread(target=mqtt_command_listener, daemon=True)
    listener.start()

    next_poll_ts = 0.0
    last_label = ""

    while True:
        now = datetime.now(TZ)

        # 1. Richiesta manuale dal pulsante "Sincronizza storico"
        if manual_sync_requested.is_set():
            manual_sync_requested.clear()
            run_sync(manual=True)
            next_poll_ts = time.time() + 15

        # 2. Controllo automatico ogni 7 giorni: Domenica alle 23:00
        today_key = now.strftime("%Y-%m-%d")
        if now.weekday() == 6 and now.hour == 23 and now.minute < 15 and last_weekly_date != today_key:
            last_weekly_date = today_key
            run_sync(manual=False)

        # 3. Polling dinamico basato sul voltaggio
        now_ts = time.time()
        if now_ts >= next_poll_ts:
            status, uac, pac = run_live_poll()
            interval_s, label = compute_interval(status, uac)
            if label != last_label:
                mqtt_pub(TOPIC_POLL_INTERVAL, label)
                last_label = label
            log(f"Poll={status} | UAC1={uac:.1f} V | PAC={pac:.0f} W | Prossimo giro tra {interval_s}s ({label})")
            next_poll_ts = time.time() + interval_s

        # Attesa reattiva (si sveglia subito se premi il pulsante MQTT)
        wait_s = max(1.0, min(15.0, next_poll_ts - time.time()))
        wake_event.wait(timeout=wait_s)
        wake_event.clear()


if __name__ == "__main__":
    main()
