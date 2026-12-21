# Configurazione Backup Automatico su NAS ZyXEL NSA325 v2

Il tuo NAS ZyXEL (`192.168.1.50`) è il componente ideale per custodire i backup giornalieri e non perdere mai le tue configurazioni della domotica e della wallbox.

---

## 1. Preparazione della cartella sul NAS ZyXEL
1. Accedi al pannello web del tuo ZyXEL: `http://192.168.1.50`.
2. Vai su **Administration** -> **Storage** -> **Shares** (Condivisioni).
3. Crea una nuova cartella condivisa chiamata `homeassistant_backup`.
4. Assicurati che il protocollo **Samba / CIFS (condivisione di rete)** sia attivo.

---

## 2. Collegamento in Home Assistant

In Home Assistant puoi montare la cartella di rete dello ZyXEL in modo nativo:

1. Vai su **Impostazioni** -> **Sistema** -> **Archiviazione** (Storage).
2. Fai clic su **Aggiungi posizione di rete**.
3. Compila i campi:
   - **Nome:** `NAS ZyXEL Backup`
   - **Utilizzo:** Seleziona **Backup**
   - **Server:** `192.168.1.50`
   - **Protocollo:** `SMB / CIFS`
   - **Condivisione:** `homeassistant_backup`
   - **Nome utente e Password:** Le credenziali con cui accedi allo ZyXEL.
4. Fai clic su **Connetti**.

Da questo momento, ogni notte Home Assistant salverà automaticamente una copia integrale del sistema sul tuo NAS ZyXEL a costo zero!
