# Architettura del Progetto: Opzione Gratuita vs Opzione a Pagamento

Questo documento definisce i componenti necessari per realizzare il server domotico, la gestione completa della **Wallbox WOUEJ 7kW** (avvio immediato/programmato, slider 5-32A con default a 16A) e il controllo da smartphone via remoto.

---

## 1. Il Ruolo del Tuo NAS ZyXEL NSA325 v2 (IP: 192.168.1.50)

Come verificato dall'analisi hardware, il processore ARMv5 a 32-bit con 512MB RAM dello ZyXEL non può eseguire il motore software di Home Assistant (che richiede 64-bit e 2GB+ RAM). 

**Come lo utilizziamo fin da subito nel progetto:**
- Lo ZyXEL opera come **Storage Server e Repository di Backup**:
  - Cartella condivisa SMB/NFS: `\\192.168.1.50\domotica`
  - Tutti i backup giornalieri di Home Assistant, i dati storici e i log vengono salvati in automatico sul NAS.
  - Se colleghi un disco USB al NAS, questo diventa l'archivio espandibile del sistema.

---

## 2. Confronto: Versione 100% Gratuita vs Versione a Pagamento

| Componente | Opzione 1: 100% Gratuita (Costo: 0 €) | Opzione 2: Professionale / "Zero Pensieri" |
| :--- | :--- | :--- |
| **Server di Calcolo (Host)** | **Tuo PC Windows attuale** tramite Docker Desktop o VirtualBox (HAOS) a costo 0. Lo ZyXEL fa da storage backup. | **Mini PC dedicato 24/7** (es. Lenovo M710q ricondizionato a **~80€** o Beelink N100 a **~165€**). |
| **Consumo Elettrico** | Dipende da quanto lasci acceso il PC principale. | **~6-10 Watt** fissi (circa 15€/anno in bolletta). |
| **Accesso Remoto Smartphone** | **Cloudflare Tunnel (Zero Trust)** oppure **Tailscale VPN**: gratuito per sempre, sicuro, nessuna porta aperta sul router, nessun abbonamento. | **Nabu Casa (Home Assistant Cloud)**: **~7,50€/mese** (accesso remoto istantaneo con 1 clic). |
| **Integrazione Vocale Alexa** | **AWS Lambda Smart Home Skill** personale (livello gratuito di Amazon AWS a costo 0). | Inclusa con 1 clic in **Nabu Casa** (~7,50€/mese). |
| **Integrazione Wallbox WOUEJ** | Integrazione **Tuya** / **LocalTuya** gratuita con slider personalizzato 5A-32A (default 16A). | Identica (componenti open source gratuiti). |
| **Dominio Web (per Cloudflare)** | Dominio gratuito (es. DuckDNS/Cloudflare) o dominio personale acquistato a **5-8€/anno**. | Non necessario (URL fornito da Nabu Casa). |
| **TOTALE COSTI INIZIALI** | **0 €** | **~80€ - 165€** una tantum (per il Mini PC) |
| **TOTALE CANONI MENSILI** | **0 € / mese** | **0 €** (con Cloudflare) oppure **7,50€ / mese** (con Nabu Casa) |

---

## 3. Modulo Wallbox WOUEJ 7kW: Specifiche Implementate

Il modulo è già stato predisposto nel progetto con i seguenti componenti:

1. **Slider Corrente (5A – 32A):**
   - Valore di default preimpostato a **16A**.
   - Step di regolazione a **1A alla volta**.
   - Sincronizzazione automatica con il Data Point della colonnina.

2. **Controllo Accensione / Spegnimento:**
   - **Avvio Immediato:** Pulsante ON/OFF per iniziare o fermare la ricarica all'istante.
   - **Avvio Programmato:** Impostazione orario di inizio (es. 23:00 con tariffa notturna F3).
   - **Spegnimento Programmato:** Impostazione orario di fine (es. 07:00) oppure spegnimento a timer dopo un numero di ore desiderato.

3. **Accesso Remoto da Smartphone:**
   - Tramite l'app ufficiale **Home Assistant** (iOS e Android).
   - Connessione protetta crittografata end-to-end senza esporre la rete di casa a rischi.
