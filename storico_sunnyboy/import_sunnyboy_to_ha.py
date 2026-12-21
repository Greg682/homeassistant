#!/usr/bin/env python3
"""
Importa in modo sicuro e atomico lo storico SMA Sunny Boy 3600TL-21 (2023-2026)
nelle tabelle statistics e statistics_short_term di Home Assistant.
Eseguire SOLO con il container homeassistant fermo.
"""

import json
import os
import shutil
import sqlite3
import sys
import time

DB_PATH = "/opt/homeassistant/home-assistant_v2.db"
PAYLOAD_PATH = "/tmp/sunnyboy_import/sunnyboy_stats_payload.json"


def main():
    if not os.path.exists(DB_PATH):
        print(f"ERRORE: database non trovato in {DB_PATH}")
        sys.exit(1)
    if not os.path.exists(PAYLOAD_PATH):
        print(f"ERRORE: file dati non trovato in {PAYLOAD_PATH}")
        sys.exit(1)

    # Backup automatico del database prima di toccare qualsiasi riga
    bak_path = f"{DB_PATH}.bak_{int(time.time())}"
    shutil.copy2(DB_PATH, bak_path)
    print(f"[OK] Backup database creato: {bak_path}")

    with open(PAYLOAD_PATH, "r", encoding="utf-8") as f:
        payload = json.load(f)

    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        cur = conn.cursor()

        # Trova metadata_id dei due sensori Sunny Boy
        cur.execute(
            "SELECT id, statistic_id FROM statistics_meta WHERE statistic_id IN (?, ?)",
            ("sensor.sunnyboy_energia_totale", "sensor.sunnyboy_potenza_solare"),
        )
        meta = {row[1]: row[0] for row in cur.fetchall()}
        print(f"[OK] Metadata trovati: {meta}")

        if "sensor.sunnyboy_energia_totale" not in meta:
            print("ERRORE: sensor.sunnyboy_energia_totale non trovato in statistics_meta!")
            sys.exit(1)

        energy_id = meta["sensor.sunnyboy_energia_totale"]
        power_id = meta.get("sensor.sunnyboy_potenza_solare")
        now_ts = time.time()

        # Verifica colonne esistenti nella tabella statistics
        cur.execute("PRAGMA table_info(statistics)")
        stats_cols = {r[1] for r in cur.fetchall()}

        with conn:
            # 1. Energia Totale -> statistics (orari ultimi 60gg + giornalieri 2023-2026)
            cur.execute("DELETE FROM statistics WHERE metadata_id = ?", (energy_id,))
            energy_rows = payload["energy_statistics"]
            cur.executemany(
                """
                INSERT INTO statistics
                    (created_ts, metadata_id, start_ts, state, sum)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(now_ts, energy_id, float(ts), float(val), float(val)) for ts, val in energy_rows],
            )
            print(f"[OK] Inserite {len(energy_rows)} righe in statistics per Energia Totale")

            # 2. Energia Totale -> statistics_short_term (ultimi 2 giorni ogni 5 minuti, allineato a 67104.865)
            cur.execute("DELETE FROM statistics_short_term WHERE metadata_id = ?", (energy_id,))
            st_rows = payload["energy_short_term"]
            cur.executemany(
                """
                INSERT INTO statistics_short_term
                    (created_ts, metadata_id, start_ts, state, sum)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(now_ts, energy_id, float(ts), float(val), float(val)) for ts, val in st_rows],
            )
            print(f"[OK] Inserite {len(st_rows)} righe in statistics_short_term per Energia Totale")

            # 3. Potenza Solare (W) -> statistics (ultimi 60 giorni: media, min, max orari)
            if power_id is not None:
                p_rows = payload["power_statistics"]
                min_p_ts = float(p_rows[0][0])
                max_p_ts = float(p_rows[-1][0])
                cur.execute(
                    "DELETE FROM statistics WHERE metadata_id = ? AND start_ts >= ? AND start_ts <= ?",
                    (power_id, min_p_ts, max_p_ts),
                )
                if "mean_weight" in stats_cols:
                    cur.executemany(
                        """
                        INSERT INTO statistics
                            (created_ts, metadata_id, start_ts, mean, mean_weight, min, max)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (now_ts, power_id, float(ts), float(mean), 3600.0, float(mn), float(mx))
                            for ts, mean, mn, mx in p_rows
                        ],
                    )
                else:
                    cur.executemany(
                        """
                        INSERT INTO statistics
                            (created_ts, metadata_id, start_ts, mean, min, max)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (now_ts, power_id, float(ts), float(mean), float(mn), float(mx))
                            for ts, mean, mn, mx in p_rows
                        ],
                    )
                print(f"[OK] Inserite {len(p_rows)} righe in statistics per Potenza Solare (W)")

        # Controllo integrità SQLite
        cur.execute("PRAGMA integrity_check")
        chk = cur.fetchone()[0]
        print(f"[OK] Integrita database SQLite: {chk}")
        if chk != "ok":
            print("ATTENZIONE: controllo integrita non ok, ripristino backup...")
            shutil.copy2(bak_path, DB_PATH)
            sys.exit(1)

    finally:
        conn.close()

    print("\n=== IMPORTAZIONE COMPLETATA CON SUCCESSO! ===")


if __name__ == "__main__":
    main()
