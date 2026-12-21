# Integrazione Inverter SMA Sunny Boy SB 3600TL-21 (Bluetooth + Demone Dinamico + Auto-Recupero)

## 1. Hardware e Parametri Rilevati
* **Modello Inverter:** `SMA Sunny Boy SB 3600TL-21` (Seriale `2130120314`, FW `02.54.02.R`)
* **Indirizzo MAC Bluetooth:** `00:80:25:A5:64:32` (SMA NetID `01`, password utente `0000`)
* **Dongle USB sul Nettop (`192.168.1.52`):** **CSR8510 A10 originale** (`manufacturer=10`, `REV_8891`, zero workaround/errori, segnale ~`67,5%`).

---

## 2. Architettura Attiva sul Nettop (Debian 12)
1. **Demone coordinato `sunnyboy-daemon.service` (`/opt/homeassistant/sunnyboy_daemon.py`):**
   * **Polling adattivo sul voltaggio AC (`UAC1`):**
     * `< 240 V` → ogni **5 minuti** (`300 s`)
     * `240 V – 248 V` → ogni **2 minuti** (`120 s`)
     * `> 248 V` → ogni **1 minuto** (`60 s`, pre-allarme sovratensione CEI 0-21 `253 V`)
   * **Pulsante manuale MQTT (`Sincronizza storico`):** ascolta `sbfspot/command/sync` e lancia subito `sunnyboy_sync_gaps.py --manual` con lock Bluetooth esclusivo.
   * **Controllo automatico settimanale:** ogni **Domenica alle `23:00`**.
2. **Recupero automatico buchi archivio (`/opt/homeassistant/sunnyboy_sync_gaps.py`):**
   * Confronta gli ultimi **8 giorni** (a 5 minuti dalla memoria dell'inverter) con `home-assistant_v2.db`.
   * Se trova ore mancanti/disallineate (`> 0,05 kWh`): ferma HA, salva backup `home-assistant_v2.db.bak_auto`, integra i dati mancanti, esegue `PRAGMA integrity_check` e riavvia HA. Se l'archivio è integro non riavvia HA.
   * In caso di errore invia email via Gmail SMTP (`/opt/homeassistant/sunnyboy_mail.env`, `chmod 600`) a `grangelino@gmail.com` (*Mittente:* `FOTOVOLTAICO Sunny Boy`, *Oggetto:* `FOTOVOLTAICO Sunny Boy - ERRORE recupero dati`) con allegato `.txt` diagnostico completo.
3. **Broker MQTT locale:** `mosquitto` su `127.0.0.1:1883`.

---

## 3. Plancia & Sensori in Home Assistant
* **Plancia dedicata:** **Fotovoltaico** (`dashboard/fotovoltaico.yaml`, URL `/fotovoltaico-solare`) con 2 schede:
  * **In Diretta:** lancetta `0–3600 W`, riepilogo produzione, **Produzione Oraria (2 giorni)**, **Curva Potenza (48 ore)**, Stringa 1/2 DC, Parametri Rete AC con **Frequenza Lettura Dinamica** e **Allarme Sovratensione (`≥ 250 V`)**.
  * **Storico:** **Produzione Oraria (7 giorni)**, **Giornaliera (2 settimane)**, **Mensile (2 anni scorrevoli, storico permanente dal 2023)**, pulsante **`Sincronizza storico`** e stato **`Ultimo Controllo / Ripristino`**.
* **Recorder:** `purge_keep_days: 7` (finestra mobile 7 giorni per dati grezzi; statistiche giornaliere e mensili permanenti).

---

## 4. Comandi Utili sul Nettop (SSH `greg@192.168.1.52` → `su -`)
* Stato demone: `systemctl status sunnyboy-daemon`
* Log in diretta del demone: `journalctl -u sunnyboy-daemon -f`
* Test invio email diagnostica: `python3 /opt/homeassistant/sunnyboy_sync_gaps.py --test-email`
