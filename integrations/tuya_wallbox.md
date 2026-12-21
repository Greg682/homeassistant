# Configurazione Wallbox WOUEJ 7kW (Tuya / LocalTuya)

## 0. Parametri Hardware e Mappa dei Registri (DP) Rilevati
* **Device ID (ID virtuale):** `bffb648e55e2d84f86kvym`
* **Local Key:** `<REDACTED_LOCAL_KEY>`
* **MAC Address:** `d8:d6:68:55:d0:a5`
* **Indirizzo IP Locale:** `192.168.1.21` *(Porta 6668 TCP Tuya attiva - Protocollo v3.5)*
* **Veicolo rilevato:** Citroën ë-C4 (Batteria 44 kWh)
* **Stato Integrazione:** ✅ Completata con successo tramite `tuya_local`

### Mappa dei Registri (Data Points) Reali della Colonnina:
| DP ID | Codice Tuya | Tipo | Descrizione & Unità | Note |
| :---: | :--- | :---: | :--- | :--- |
| **121** | `current_limit` | Integer | **Limite Corrente Impostato (Ampere)** | **Slider sbloccato da 6A a 32A (step 1A)!** |
| **101** | `available_current_options` | String | Opzioni mostrate da Smart Life (`"162432"`) | Il motivo per cui l'app Smart Life limitava a 16/24/32 |
| **18** | `switch` | Boolean | Interruttore Avvio / Arresto Carica | True = Avvia carica, False = Ferma carica |
| **3** | `work_state` | Enum | Stato operativo | charger_free, charger_insert, charger_charging... |
| **14** | `work_mode` | Enum | Modalità | charge_now, charge_energy, charge_schedule... |
| **105** | `charger_temperature` | Integer | Temperatura Colonnina (°C) | Scala 10 (280 = 28.0 °C) |
| **107** | `l1_voltage` | Integer | Tensione Rete Fase L1 (Volt) | Scala 10 (2303 = 230.3 V) |
| **108** | `l1_current` | Integer | Corrente Erogata Istantanea L1 (A) | Corrente reale in assorbimento |
| **112** | `power` | Integer | Potenza Istantanea Erogata (W) | Potenza in tempo reale |
| **1** | `forward_energy_total` | Integer | Energia Totale Storica (kWh) | Scala 100 |
| **25** | `charge_energy_once` | Integer | Energia Sessione Corrente (kWh) | Scala 100 |
| **118** | `standby_led_switch` | Boolean | Accensione/Spegnimento LED standby | Personalizzazione estetica |
| **119** | `charging_status` | Enum | Stato disponibilità | available, charging... |
| **120** | `enable_scheduled_charging`| Boolean | Abilita ricarica programmata | |
| **122** | `vehicle_name` | String | Nome Veicolo (`E-C4`) | |
| **123** | `vehicle_battery_capacity`| Integer | Capacità Batteria (`44` kWh) | |

---

## 1. Il problema risolto
L'applicazione Smart Life limita la selezione della corrente a soli tre valori fissi (16A, 24A, 32A).
Con il profilo `wouej_7kw_ev_charger.yaml` caricato in `tuya_local`, abbiamo mappato il **Data Point 121** come entità `number` con range continuo:
* **Min:** 6A
* **Max:** 32A
* **Step:** 1A

---

## 2. Plancia Dedicata "Ricarica Auto"
È stata creata e configurata una plancia dedicata autonoma nel menu laterale di Home Assistant:
👉 URL: `http://192.168.1.45/ricarica-auto`

### Elementi implementati dall'alto in basso:
1. **Badge Stato Cavo (in testata):**
   - 🔴 **Scollegato (Rosso)**: Quando il cavo non è inserito nell'auto.
   - 🟠 **Collegato (Arancione)**: Cavo inserito e auto pronta per la carica.
   - 🟢 **In carica (Verde)**: Ricarica in corso.
2. **Pulsante Grande Avvia / Arresta:** Interruttore toggle touch per avviare o fermare la carica.
3. **Slider Corrente (5A – 32A, default 16A):** Regolazione continua a step di 1 Ampere sincronizzata con la colonnina.
4. **Modalità di Avvio:** Selezione tra *Avvio immediato* e *Ora di avvio* (con orologio orario di partenza).
5. **Condizione di Arresto:** Selezione tra:
   - *Arresto al 100% della carica*
   - *Arresto all'80% della carica*
   - *Carica [numero kWh]* (con selettore kWh)
   - *Arresta alle [ora di arresto]* (con orologio orario di fine).
6. **Telemetria di Sessione Attiva:**
   - Tempo trascorso dall'avvio (HH:MM).
   - Corrente reale erogata (A).
   - Tensione di ingresso (V).
   - Energia erogata nella sessione (kWh).
   - Potenza istantanea assorbita (W).
   - Grafico storico potenza e temperatura interna (°C).
L'applicazione Smart Life limita la selezione della corrente a soli tre valori fissi (16A, 24A, 32A).
Con Home Assistant possiamo interagire direttamente con il **Data Point (DP)** del dispositivo via protocollo Tuya, abilitando uno slider da **6A a 32A a step di 1A**.

---

## 2. Metodi di Integrazione in Home Assistant

### Metodo A: Integrazione "Tuya" Ufficiale (Cloud)
1. In Home Assistant vai su **Impostazioni** -> **Dispositivi e Servizi** -> **Aggiungi Integrazione** -> cerca **Tuya**.
2. Scansiona il QR code mostrato a schermo usando l'app **Smart Life** (scheda *Profilo* -> icona scanner in alto a destra).
3. La colonnina verrà importata automaticamente con tutte le entità rilevate.

### Metodo B: "LocalTuya" o "Tuya Local" (Controllo 100% Locale, Senza Cloud)
Disponibile tramite HACS (Home Assistant Community Store):
- Comunica con la colonnina direttamente via IP locale sulla tua rete Wi-Fi.
- Tempo di risposta istantaneo (< 50 millisecondi).
- Continua a funzionare anche se la connessione Internet è assente.
- Permette di mappare manualmente il DP della corrente come entità `number` con range `min: 6, max: 32, step: 1`.

---

## 3. Entità create per la Plancia (Lovelace Dashboard)

Una volta integrata, nella dashboard Lovelace puoi aggiungere una scheda scheda con:

```yaml
type: entities
title: Stazione di Ricarica WOUEJ 7kW
show_header_toggle: false
entities:
  - entity: input_number.wouej_charging_current
    name: Corrente Desiderata
  - entity: sensor.wouej_tensione_rete
    name: Tensione (V)
  - entity: sensor.wouej_potenza_istantanea
    name: Potenza Erogata (kW)
  - entity: sensor.wouej_energia_totale
    name: Totale Ricarica (kWh)
  - entity: switch.wouej_interruttore_ricarica
    name: Avvia / Interrompi Carica
```
