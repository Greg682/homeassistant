# Home Assistant su Nettop Foxconn nT-330i

Guida completa, specifiche hardware, considerazioni prestazionali e procedura di installazione e migrazione per configurare **Home Assistant** sul nettop **Foxconn nT-330i**.

---

## Indice
1. [Specifiche Hardware Foxconn nT-330i](#1-specifiche-hardware-foxconn-nt-330i)
2. [Identificazione RAM e Compatibilità](#2-identificazione-ram-e-compatibilità)
3. [Analisi Prestazioni: 2 GB di RAM e Architettura](#3-analisi-prestazioni-2-gb-di-ram-e-architettura)
4. [Perché Debian Minimal + Docker (e non HAOS)?](#4-perché-debian-minimal--docker-e-non-haos)
5. [Guida all'Installazione Passo-Passo](#5-guida-allinstallazione-passo-passo)
   - [Fase 1: Preparazione materiale](#fase-1-preparazione-materiale)
   - [Fase 2: Creazione chiavetta USB con Rufus](#fase-2-creazione-chiavetta-usb-con-rufus)
   - [Fase 3: Installazione di Debian 12 sul Nettop](#fase-3-installazione-di-debian-12-sul-nettop)
   - [Fase 4: Installazione Docker e Container Home Assistant](#fase-4-installazione-docker-e-container-home-assistant)
6. [Trasferimento Account e Dati dal PC Desk](#6-trasferimento-account-e-dati-dal-pc-desk)

---

## 1. Specifiche Hardware Foxconn nT-330i

* **Processore:** Intel Atom 330 (Dual-Core, 4 Thread con Hyper-Threading, 1.6 GHz, architettura 64-bit x86_64).
* **Chipset / Grafica:** NVIDIA ION (GeForce 9400M).
* **RAM:**
  * **Formato:** SO-DIMM (200 pin per notebook).
  * **Tecnologia:** DDR2.
  * **Frequenza:** 667 MHz (PC2-5300) o 800 MHz (PC2-6400).
  * **Numero slot:** 1 solo slot (Single Channel).
  * **Capacità massima:** Fino a 4 GB (singolo banco DDR2 SO-DIMM da 4 GB).
* **Archiviazione:** 1 alloggiamento per hard disk o SSD da **2.5 pollici SATA II** (3 Gbps).
* **Firmware:** **Legacy BIOS (MBR)** standard (non supporta nativamente il boot UEFI).

---

## 2. Identificazione RAM e Compatibilità

Durante l'analisi del modulo RAM disponibile (`SK hynix 4GB 1Rx16 PC4-2400T-SC0-11`, P/N: `HMA851S6AFR6N-UH`):
* **Tipologia:** DDR4 SO-DIMM (260 pin, 2400 MHz, 1.2V).
* **Compatibilità:** **NON compatibile** con il nettop nT-330i. Il nettop richiede tassativamente banchi **DDR2** a 200 pin (1.8V). La tacca di inserimento fisica e il voltaggio sono incompatibili.

---

## 3. Analisi Prestazioni: 2 GB di RAM e Architettura

* **2 GB di RAM sono sufficienti?**
  Sì, per le funzioni essenziali di Home Assistant (integrazioni Zigbee/Z-Wave, Shelly, sensori, luci, automazioni locali).
* **Limiti da considerare:**
  Evitare componenti aggiuntivi ad alto consumo come server di elaborazione video (*Frigate*), compilazione locale di firmware (*ESPHome*) o database pesanti (*InfluxDB + Grafana*), che saturerebbero la memoria provocando crash per OOM (*Out Of Memory*).
* **Disco SSD consigliato:**
  L'utilizzo di un disco SSD SATA (come quello da 120 GB impiegato) al posto di un vecchio disco meccanico è fondamentale per la reattività del sistema operativo e la scrittura dei log.

---

## 4. Perché Debian Minimal + Docker (e non HAOS)?

L'immagine ufficiale **Home Assistant OS (HAOS Generic x86-64)** richiede obbligatoriamente il boot **UEFI**. Il Foxconn nT-330i supporta solo **Legacy BIOS (MBR)**. 

Inoltre, sul piano prestazionale, la combinazione **Debian Minimal + Docker** è nettamente superiore:

| Caratteristica | Home Assistant OS (HAOS) via Clover | Debian 12 Minimal + Docker |
| :--- | :--- | :--- |
| **Boot** | Richiede chiavetta USB ponte (Clover EFI) fissa | Nativo da SSD in Legacy BIOS / MBR |
| **RAM occupata al boot** | ~1.2 – 1.4 GB (Supervisor + 7 container interni) | **~500 – 600 MB totali** |
| **RAM libera residua** | ~600 – 800 MB (rischio continuo di swap) | **~1.4 – 1.5 GB liberi** |
| **Carico CPU (Atom 330)** | Più alto per diagnostica continua del Supervisor | Bassissimo, sistema pulito e reattivo |

---

## 5. Guida all'Installazione Passo-Passo

### Fase 1: Preparazione materiale
1. Monta l'SSD da 120 GB all'interno dell'nT-330i.
2. Collega il nettop al router tramite cavo Ethernet.
3. Collega temporaneamente un monitor e una tastiera USB.

### Fase 2: Creazione chiavetta USB con Rufus
1. Scarica l'immagine ISO netinst ufficiale: [Debian 12 Netinst (amd64)](https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/debian-12.8.0-amd64-netinst.iso).
2. Scarica ed esegui [Rufus](https://rufus.ie/).
3. Inserisci la chiavetta USB e configurala:
   * **Dispositivo:** seleziona la chiavetta USB.
   * **Selezione boot:** seleziona il file ISO di Debian appena scaricato.
   * **Schema partizione:** **MBR** *(essenziale per il BIOS Legacy)*.
   * **Sistema destinazione:** **BIOS (o UEFI-CSM)**.
   * Clicca su **AVVIA** (seleziona Modalità DD se richiesto).

### Fase 3: Installazione di Debian 12 sul Nettop
1. Inserisci la chiavetta nel nettop, accendi e premi **F11** (o **Del**) per selezionare il boot da USB.
2. Scegli **Install**.
3. Configura lingua, tastiera e rete.
4. Imposta la **password di root** e crea il tuo **utente principale** con relativa password.
5. Nel partizionamento del disco:
   * Seleziona *Guidato - usa l'intero disco*.
   * Seleziona l'SSD da 120 GB.
   * Seleziona *Tutti i file in una sola partizione* e conferma la scrittura su disco.
6. **Selezione del software (Fase critica per la RAM):**
   * ❌ **Deseleziona** *"Ambiente desktop Debian"* e *"GNOME"*.
   *  **Seleziona solo**:
     * `server SSH`
     * `utilità di sistema standard`
7. Conferma l'installazione del bootloader **GRUB** sull'MBR dell'SSD (es. `/dev/sda`).
8. Al termine, rimuovi la chiavetta e riavvia.

### Fase 4: Installazione Docker e Container Home Assistant
Dal tuo PC Windows, apri **PowerShell** e collegati via SSH:
```powershell
ssh tuo_utente@IP_DEL_NETTOP
```

Diventa amministratore:
```bash
su -
```

Installa Docker con lo script ufficiale:
```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
```

Crea la cartella di configurazione e lancia Home Assistant con riavvio automatico:
```bash
mkdir -p /opt/homeassistant

docker run -d \
  --name homeassistant \
  --privileged \
  --restart=unless-stopped \
  -e TZ=Europe/Rome \
  -v /opt/homeassistant:/config \
  --network=host \
  ghcr.io/home-assistant/home-assistant:stable
```

Home Assistant sarà raggiungibile all'indirizzo:
`http://IP_DEL_NETTOP:8123`

---

## 6. Trasferimento Account e Dati dal PC Desk

Per clonare l'account, le impostazioni, le dashboard e le automazioni dal PC Desktop al nuovo nettop:

1. **Creazione del Backup sul PC Desk:**
   * Su Home Assistant (PC Desk), vai su **Impostazioni** > **Sistema** > **Backup**.
   * Crea un backup e scaricalo sul PC (file `.tar`).
2. **Estrazione dei dati:**
   * Apri il file `.tar` con 7-Zip o WinRAR.
   * All'interno, apri l'archivio `homeassistant.tar.gz` (o `homeassistant.tar`).
   * Estrai il contenuto della cartella `data` (inclusa la cartella nascosta **`.storage`**, `configuration.yaml`, ecc.).
3. **Copia sul Nettop:**
   * Connettiti via **WinSCP** (protocollo SFTP/SCP) all'indirizzo IP del nettop.
   * Entra nella cartella remota `/opt/homeassistant`.
   * Trascina tutti i file estratti dentro `/opt/homeassistant`.
4. **Ripristino permessi e riavvio container:**
   Dal terminale SSH del nettop:
   ```bash
   sudo chown -R 1000:1000 /opt/homeassistant
   docker restart homeassistant
   ```
5. Accedendo a `http://IP_DEL_NETTOP:8123` si aprirà direttamente la pagina di login con le tue consuete credenziali, con tutte le entità e configurazioni intatte.
