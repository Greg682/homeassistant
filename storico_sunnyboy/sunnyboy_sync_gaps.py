#!/usr/bin/env python3
"""
Recupero dati storici SMA Sunny Boy 3600TL-21 -> Home Assistant.
- Controlla gli ultimi 8 giorni (copre con margine la finestra settimanale).
- Se rileva ore mancanti/disallineate (> 0.05 kWh), ferma HA, fa backup DB,
  ripara statistics e statistics_short_term in transazione atomica e riavvia HA.
- Se NON ci sono buchi, NON riavvia Home Assistant.
- In caso di errore durante il recupero (es. Bluetooth ko / errore DB) invia
  email di avviso a grangelino@gmail.com con allegato diagnostico completo.
"""

import argparse
import glob
import os
import re
import shutil
import smtplib
import sqlite3
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Rome")
DB_PATH = "/opt/homeassistant/home-assistant_v2.db"
BAK_PATH = "/opt/homeassistant/home-assistant_v2.db.bak_auto"
SBFSPOT_BIN = "/usr/local/bin/sbfspot.3/SBFspot"
BACKFILL_CFG = "/opt/homeassistant/sbfspot_backfill.cfg"
MAIL_ENV_FILE = "/opt/homeassistant/sunnyboy_mail.env"
EXPORT_DIR = "/tmp/sma_backfill"
MQTT_TOPIC_STATUS = "sbfspot/backfill_status"
LOG_FILE = "/var/log/sbfspot_backfill.log"

LOOKBACK_DAYS = 8
TOLERANCE_KWH = 0.05

MAIL_TO = "grangelino@gmail.com"
MAIL_FROM_NAME = "FOTOVOLTAICO Sunny Boy"
MAIL_SUBJECT = "FOTOVOLTAICO Sunny Boy - ERRORE recupero dati"


def log(msg):
    line = f"[{datetime.now(TZ).strftime('%d/%m/%Y %H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def publish_status(text):
    try:
        subprocess.run(
            [
                "/usr/bin/mosquitto_pub",
                "-h",
                "127.0.0.1",
                "-t",
                MQTT_TOPIC_STATUS,
                "-r",
                "-m",
                text,
            ],
            check=False,
            timeout=5,
        )
    except Exception:
        pass


def load_mail_config():
    cfg = {}
    if os.path.exists(MAIL_ENV_FILE):
        with open(MAIL_ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


def run_cmd_capture(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (r.stdout or "") + ("\n" + r.stderr if r.stderr else "")
        return f"$ {' '.join(cmd)} (rc={r.returncode})\n{out.strip()}\n"
    except Exception as e:
        return f"$ {' '.join(cmd)} -> EXCEPTION: {e}\n"


def collect_diagnostics(error_summary, extra_output=""):
    parts = [
        f"Data/Ora diagnostica: {datetime.now(TZ).strftime('%d/%m/%Y %H:%M:%S')}",
        f"Errore riscontrato: {error_summary}",
        "=" * 70,
    ]
    if extra_output:
        parts.append("--- Output SBFspot / Eccezione ---\n" + extra_output.strip() + "\n")
    parts.append("--- Stato Bluetooth (hciconfig -a) ---\n" + run_cmd_capture(["hciconfig", "-a"]))
    parts.append("--- Dispositivi USB (lsusb) ---\n" + run_cmd_capture(["lsusb"]))
    parts.append(
        "--- Ultimi messaggi kernel Bluetooth (dmesg) ---\n"
        + run_cmd_capture(["sh", "-c", "dmesg | grep -iE 'bluetooth|hci|csr|rfcomm|btusb' | tail -n 30"])
    )
    parts.append("--- Stato container Docker ---\n" + run_cmd_capture(["docker", "ps", "-a"]))
    parts.append("--- Uptime / Memoria ---\n" + run_cmd_capture(["sh", "-c", "uptime && free -h"]))
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as f:
                tail = "".join(f.readlines()[-60:])
            parts.append("--- Ultime 60 righe sbfspot_backfill.log ---\n" + tail)
        except Exception:
            pass
    return "\n".join(parts)


def db_has_recent_gaps_heuristic():
    """
    Se l'inverter non risponde, controlla se nel DB mancano ore o aggiornamenti
    negli ultimi 7 giorni (es. piu di 24h senza variazioni diurne o ore mancanti).
    """
    try:
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=10)
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM statistics_meta WHERE statistic_id = ?",
            ("sensor.sunnyboy_energia_totale",),
        )
        row = cur.fetchone()
        if not row:
            return True, "Sensore sensor.sunnyboy_energia_totale non trovato nel database."
        energy_id = row[0]
        now_ts = time.time()
        week_ago = now_ts - 7 * 86400
        cur.execute(
            "SELECT COUNT(*), MAX(start_ts) FROM statistics WHERE metadata_id = ? AND start_ts >= ?",
            (energy_id, week_ago),
        )
        cnt, max_ts = cur.fetchone()
        conn.close()
        if cnt is None or cnt < 160:
            return True, f"Presenti solo {cnt or 0} ore registrate su ~168 negli ultimi 7 giorni."
        if max_ts is None or (now_ts - max_ts) > 7200:
            last_dt = datetime.fromtimestamp(max_ts, TZ).strftime("%d/%m/%Y %H:%M") if max_ts else "mai"
            return True, f"Ultimo dato statistico fermo al {last_dt}."
        # Controlla se oggi (tra 08:00 e 16:00) ci sono buchi di 0 kWh seguiti da salti > 2 kWh
        return True, "Impossibile verificare l'integrita con l'inverter (comunicazione fallita)."
    except Exception as e:
        return True, f"Errore lettura database: {e}"


def send_error_email(error_summary, extra_output="", test_mode=False):
    cfg = load_mail_config()
    smtp_user = cfg.get("SMTP_USER", MAIL_TO)
    smtp_pass = cfg.get("SMTP_PASS", "")
    smtp_host = cfg.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(cfg.get("SMTP_PORT", "587"))
    mail_to = cfg.get("MAIL_TO", MAIL_TO)

    if not smtp_pass:
        log("ATTENZIONE: SMTP_PASS non configurata in /opt/homeassistant/sunnyboy_mail.env - email non inviata.")
        return False

    diag_text = collect_diagnostics(error_summary, extra_output)
    msg = EmailMessage()
    msg["From"] = f"{MAIL_FROM_NAME} <{smtp_user}>"
    msg["To"] = mail_to
    msg["Subject"] = MAIL_SUBJECT + (" [TEST]" if test_mode else "")

    body = (
        "Ciao,\n\n"
        "l'app FOTOVOLTAICO Sunny Boy ha tentato di verificare e recuperare eventuali dati mancanti "
        "dall'archivio dell'inverter SMA Sunny Boy 3600TL-21, ma ha riscontrato dei problemi.\n\n"
        f"Data/Ora: {datetime.now(TZ).strftime('%d/%m/%Y %H:%M:%S')}\n"
        f"Dettaglio errore: {error_summary}\n\n"
        "In allegato trovi il file diagnostico completo degli errori riscontrati "
        "(stato Bluetooth, USB, log kernel dmesg, stato Docker e log SBFspot).\n\n"
        "--\n"
        "FOTOVOLTAICO Sunny Boy (HomeServer 192.168.1.52)\n"
    )
    msg.set_content(body)
    msg.add_attachment(
        diag_text.encode("utf-8"),
        maintype="text",
        subtype="plain",
        filename=f"diagnostica_sunnyboy_{datetime.now(TZ).strftime('%Y%m%d_%H%M')}.txt",
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        log(f"Email di avviso errore inviata con successo a {mail_to}.")
        return True
    except Exception as e:
        log(f"ERRORE durante invio email SMTP: {e}")
        return False


def run_sbfspot_export():
    shutil.rmtree(EXPORT_DIR, ignore_errors=True)
    os.makedirs(EXPORT_DIR, exist_ok=True)
    cmd = [
        SBFSPOT_BIN,
        "-v",
        "-finq",
        "-nosql",
        "-am2",
        f"-ad{LOOKBACK_DAYS}",
        f"-cfg:{BACKFILL_CFG}",
    ]
    log("Avvio lettura archivio interno Sunny Boy via Bluetooth...")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        combined = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
        if res.returncode != 0 or "CRITICAL:" in combined:
            log(f"SBFspot fallito (rc={res.returncode}).")
            return False, combined
        return True, combined
    except Exception as e:
        log(f"Eccezione durante esecuzione SBFspot: {e}")
        return False, str(e)


def parse_inverter_exports():
    five_min = []
    for df in sorted(glob.glob(os.path.join(EXPORT_DIR, "*", "SunnyBoy-????????.csv"))):
        with open(df, "r", encoding="utf-8", errors="ignore") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if idx == 0 or not line or ";" not in line:
                    continue
                parts = line.split(";")
                if len(parts) < 3:
                    continue
                m = re.match(
                    r"^(\d{2})/(\d{2})/(\d{4})\s+(\d{2}):(\d{2}):(\d{2})$",
                    parts[0].strip(),
                )
                if not m:
                    continue
                dd, mm, yyyy, hh, mi, ss = map(int, m.groups())
                tot = float(parts[1].strip().replace(",", "."))
                kw = float(parts[2].strip().replace(",", "."))
                if tot <= 0:
                    continue
                dt_local = datetime(yyyy, mm, dd, hh, mi, ss, tzinfo=TZ)
                five_min.append((dt_local.timestamp(), round(tot, 3), round(kw * 1000.0, 1)))

    if not five_min:
        return None

    five_min.sort(key=lambda x: x[0])

    cleaned_5m = []
    max_seen = 0.0
    for ts, tot, pw in five_min:
        if tot < max_seen:
            tot = max_seen
        else:
            max_seen = tot
        cleaned_5m.append((ts, tot, pw))

    first_dt = datetime.fromtimestamp(cleaned_5m[0][0], TZ)
    start_day = date(first_dt.year, first_dt.month, first_dt.day)
    start_h = int(datetime(start_day.year, start_day.month, start_day.day, 0, 0, tzinfo=TZ).timestamp())

    now_local = datetime.now(TZ)
    end_h = int(
        datetime(now_local.year, now_local.month, now_local.day, now_local.hour, 0, tzinfo=TZ).timestamp()
    )

    prev_day = start_day - timedelta(days=1)
    baseline_kwh = None
    for mf in sorted(glob.glob(os.path.join(EXPORT_DIR, "*", "SunnyBoy-??????.csv"))):
        with open(mf, "r", encoding="utf-8", errors="ignore") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if idx == 0 or not line or ";" not in line:
                    continue
                parts = line.split(";")
                if len(parts) < 3:
                    continue
                m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", parts[0].strip())
                if not m:
                    continue
                dd, mm, yyyy = map(int, m.groups())
                tot = float(parts[1].strip().replace(",", "."))
                if tot > 0 and date(yyyy, mm, dd) == prev_day:
                    baseline_kwh = round(tot, 3)

    if baseline_kwh is None:
        baseline_kwh = cleaned_5m[0][1]

    hourly_5m_energy = defaultdict(list)
    hourly_5m_power = defaultdict(list)
    for ts, tot, pw in cleaned_5m:
        h_ts = int(ts // 3600) * 3600
        hourly_5m_energy[h_ts].append(tot)
        hourly_5m_power[h_ts].append(pw)

    energy_hourly = {}
    power_hourly = {}
    cur_val = baseline_kwh
    h = start_h
    while h <= end_h:
        if h in hourly_5m_energy:
            mx_val = max(hourly_5m_energy[h])
            if mx_val > cur_val:
                cur_val = mx_val
            pws = hourly_5m_power[h]
            power_hourly[h] = (
                round(sum(pws) / len(pws), 1),
                round(min(pws), 1),
                round(max(pws), 1),
            )
        else:
            power_hourly[h] = (0.0, 0.0, 0.0)
        energy_hourly[h] = round(cur_val, 3)
        h += 3600

    return {
        "start_h": start_h,
        "end_h": end_h,
        "baseline_kwh": baseline_kwh,
        "energy_hourly": energy_hourly,
        "power_hourly": power_hourly,
        "cleaned_5m": cleaned_5m,
    }


def detect_gaps_in_db(inv_data):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=15)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, statistic_id FROM statistics_meta WHERE statistic_id IN (?, ?)",
            ("sensor.sunnyboy_energia_totale", "sensor.sunnyboy_potenza_solare"),
        )
        meta = {r[1]: r[0] for r in cur.fetchall()}
        if "sensor.sunnyboy_energia_totale" not in meta:
            return None, "Sensore sensor.sunnyboy_energia_totale non trovato in statistics_meta."

        energy_id = meta["sensor.sunnyboy_energia_totale"]
        start_h = inv_data["start_h"]
        end_h = inv_data["end_h"]

        cur.execute(
            "SELECT start_ts, state, sum FROM statistics WHERE metadata_id = ? AND start_ts < ? ORDER BY start_ts DESC LIMIT 1",
            (energy_id, float(start_h)),
        )
        prev_row = cur.fetchone()
        sum_offset = 0.0
        if prev_row and prev_row[1] is not None and prev_row[2] is not None:
            sum_offset = round(float(prev_row[2]) - float(prev_row[1]), 4)

        cur.execute(
            "SELECT CAST(start_ts AS INTEGER), sum FROM statistics WHERE metadata_id = ? AND start_ts >= ? AND start_ts <= ?",
            (energy_id, float(start_h), float(end_h)),
        )
        db_sums = {int(r[0]): float(r[1]) for r in cur.fetchall() if r[1] is not None}

        missing_or_wrong = []
        sorted_hours = sorted(inv_data["energy_hourly"].keys())
        prev_inv = inv_data["baseline_kwh"]
        prev_db = (
            prev_row[2]
            if prev_row and prev_row[2] is not None
            else inv_data["baseline_kwh"] + sum_offset
        )

        for h in sorted_hours:
            inv_val = inv_data["energy_hourly"][h]
            inv_delta = round(inv_val - prev_inv, 3)
            expected_sum = round(inv_val + sum_offset, 3)

            if h not in db_sums:
                missing_or_wrong.append((h, "mancante", inv_delta, 0.0))
            else:
                db_val = db_sums[h]
                db_delta = round(db_val - prev_db, 3)
                if abs(db_val - expected_sum) > TOLERANCE_KWH or abs(db_delta - inv_delta) > TOLERANCE_KWH:
                    missing_or_wrong.append((h, "discrepanza", inv_delta, db_delta))
                prev_db = db_val
            prev_inv = inv_val

        return missing_or_wrong, {"meta": meta, "sum_offset": sum_offset}
    finally:
        conn.close()


def repair_database(inv_data, info):
    meta = info["meta"]
    sum_offset = info["sum_offset"]
    energy_id = meta["sensor.sunnyboy_energia_totale"]
    power_id = meta.get("sensor.sunnyboy_potenza_solare")
    start_h = inv_data["start_h"]
    end_h = inv_data["end_h"]

    log("Arresto temporaneo container homeassistant per aggiornamento sicuro del DB...")
    subprocess.run(["docker", "stop", "homeassistant"], check=True, timeout=90)

    try:
        shutil.copy2(DB_PATH, BAK_PATH)
        log(f"Backup di sicurezza salvato in {BAK_PATH}")

        conn = sqlite3.connect(DB_PATH, timeout=30)
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA table_info(statistics)")
            stats_cols = {r[1] for r in cur.fetchall()}
            now_ts = time.time()

            with conn:
                cur.execute(
                    "DELETE FROM statistics WHERE metadata_id = ? AND start_ts >= ? AND start_ts <= ?",
                    (energy_id, float(start_h), float(end_h)),
                )
                e_rows = [
                    (now_ts, energy_id, float(h), float(val), round(float(val) + sum_offset, 3))
                    for h, val in sorted(inv_data["energy_hourly"].items())
                ]
                cur.executemany(
                    "INSERT INTO statistics (created_ts, metadata_id, start_ts, state, sum) VALUES (?, ?, ?, ?, ?)",
                    e_rows,
                )

                st_start = max(start_h, end_h - 48 * 3600)
                cur.execute(
                    "DELETE FROM statistics_short_term WHERE metadata_id = ? AND start_ts >= ?",
                    (energy_id, float(st_start)),
                )
                five_min_map = {
                    int(ts // 300) * 300: tot
                    for ts, tot, _ in inv_data["cleaned_5m"]
                    if ts >= st_start
                }
                cur_val = inv_data["energy_hourly"].get(st_start - 3600, inv_data["baseline_kwh"])
                st_rows = []
                t = st_start
                while t <= end_h:
                    if t in five_min_map and five_min_map[t] > cur_val:
                        cur_val = five_min_map[t]
                    st_rows.append(
                        (now_ts, energy_id, float(t), float(cur_val), round(float(cur_val) + sum_offset, 3))
                    )
                    t += 300
                cur.executemany(
                    "INSERT INTO statistics_short_term (created_ts, metadata_id, start_ts, state, sum) VALUES (?, ?, ?, ?, ?)",
                    st_rows,
                )

                if power_id is not None:
                    cur.execute(
                        "DELETE FROM statistics WHERE metadata_id = ? AND start_ts >= ? AND start_ts <= ?",
                        (power_id, float(start_h), float(end_h)),
                    )
                    if "mean_weight" in stats_cols:
                        cur.executemany(
                            "INSERT INTO statistics (created_ts, metadata_id, start_ts, mean, mean_weight, min, max) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            [
                                (now_ts, power_id, float(h), float(mn_w), 3600.0, float(lo), float(hi))
                                for h, (mn_w, lo, hi) in sorted(inv_data["power_hourly"].items())
                            ],
                        )
                    else:
                        cur.executemany(
                            "INSERT INTO statistics (created_ts, metadata_id, start_ts, mean, min, max) VALUES (?, ?, ?, ?, ?, ?)",
                            [
                                (now_ts, power_id, float(h), float(mn_w), float(lo), float(hi))
                                for h, (mn_w, lo, hi) in sorted(inv_data["power_hourly"].items())
                            ],
                        )

            cur.execute("PRAGMA integrity_check")
            chk = cur.fetchone()[0]
            if chk != "ok":
                log(f"ERRORE integrita SQLite ({chk}): ripristino backup...")
                shutil.copy2(BAK_PATH, DB_PATH)
                return False, f"Controllo integrita SQLite fallito: {chk}"
            log(f"Database riparato e verificato (integrity_check={chk}).")
            return True, "OK"
        finally:
            conn.close()
    except Exception as e:
        log(f"Eccezione durante riparazione DB: {e}")
        if os.path.exists(BAK_PATH):
            try:
                shutil.copy2(BAK_PATH, DB_PATH)
            except Exception:
                pass
        return False, str(e)
    finally:
        log("Riavvio container homeassistant...")
        subprocess.run(["docker", "start", "homeassistant"], check=False, timeout=60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manual", action="store_true", help="Avviato dal pulsante Sincronizza storico")
    parser.add_argument("--test-email", action="store_true", help="Invia una email di prova diagnostica")
    args = parser.parse_args()

    if args.test_email:
        ok = send_error_email(
            "Test invio email diagnostica (nessun errore reale).",
            extra_output="Test manuale richiesto dall'utente.",
            test_mode=True,
        )
        sys.exit(0 if ok else 1)

    origin = "Manuale" if args.manual else "Settimanale"
    ts_now = datetime.now(TZ).strftime("%d/%m %H:%M")
    publish_status(f"{ts_now} - Sincronizzazione ({origin}) in corso...")

    ok_exp, sbf_out = run_sbfspot_export()
    if not ok_exp:
        has_gaps, gap_note = db_has_recent_gaps_heuristic()
        err_msg = f"Impossibile leggere i dati dall'inverter via Bluetooth ({origin}). {gap_note}"
        publish_status(f"{ts_now} - ERRORE BT ({origin})")
        if has_gaps or args.manual:
            send_error_email(err_msg, extra_output=sbf_out)
        sys.exit(1)

    inv_data = parse_inverter_exports()
    if not inv_data:
        err_msg = f"SBFspot non ha restituito file 5-minuti validi ({origin})."
        log(err_msg)
        publish_status(f"{ts_now} - ERRORE export vuoto")
        send_error_email(err_msg, extra_output=sbf_out)
        sys.exit(1)

    gaps, info = detect_gaps_in_db(inv_data)
    if gaps is None:
        err_msg = f"Errore analisi DB ({origin}): {info}"
        log(err_msg)
        publish_status(f"{ts_now} - ERRORE DB")
        send_error_email(err_msg, extra_output=sbf_out)
        sys.exit(1)

    if not gaps:
        log(f"Archivio perfetto ({origin}): nessun buco negli ultimi {LOOKBACK_DAYS} giorni.")
        publish_status(f"{ts_now} - OK ({origin}, nessun buco)")
        return

    log(f"Rilevate {len(gaps)} ore mancanti/disallineate ({origin}). Avvio recupero automatico...")
    for h, reason, inv_d, db_d in gaps[:12]:
        dt_s = datetime.fromtimestamp(h, TZ).strftime("%d/%m %H:%M")
        log(f"  - {dt_s}: {reason} (inverter={inv_d:.3f} kWh, db={db_d:.3f} kWh)")

    ok_rep, rep_msg = repair_database(inv_data, info)
    if ok_rep:
        publish_status(f"{ts_now} - Riparate {len(gaps)} ore ({origin})")
        log(f"Recupero completato con successo ({len(gaps)} ore integrate).")
    else:
        err_msg = f"Riparazione database fallita ({origin}): {rep_msg}"
        publish_status(f"{ts_now} - ERRORE riparazione (backup ripristinato)")
        send_error_email(err_msg, extra_output=sbf_out + "\n" + rep_msg)
        sys.exit(1)


if __name__ == "__main__":
    main()
