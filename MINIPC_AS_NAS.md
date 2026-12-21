# Architettura Mini PC: Home Assistant + NAS All-in-One

Utilizzare un singolo Mini PC (es. basato su **Intel N100** o **Intel Core/Ryzen ricondizionato**) per gestire contemporaneamente **Home Assistant** e il ruolo di **NAS** è una delle soluzioni più diffuse ed efficienti.

---

## 1. Perché un Mini PC è perfetto anche come NAS?

1. **Potenza di calcolo enormemente superiore:**
   - Rispetto al processore single-core dello ZyXEL NSA325 v2, un processore quad-core moderno (come l'Intel N100) è circa **30-40 volte più veloce**.
2. **Consumi elettrici ridicoli:**
   - A riposo (*idle*) consuma appena **5 - 8 Watt**, equivalente a circa 10-15€ l'anno di energia elettrica lasciandolo acceso 24 ore su 24, 7 giorni su 7.
3. **Velocità di rete reale:**
   - La maggior parte dei mini PC moderni include porte Gigabit o persino **2.5 Gigabit (2.5 GbE)**, saturando la velocità di trasferimento file a oltre 115-280 MB/s.
4. **Transcodifica Hardware (Intel Quick Sync):**
   - Se desideri installare un media server come **Plex** o **Jellyfin**, la GPU integrata Intel gestisce la decodifica video 4K HDR e H.265 in tempo reale a costo computazionale nullo per la CPU.

---

## 2. Gestione dei Dischi e dello Storage

I Mini PC sono molto compatti, quindi lo storage si gestisce in due modi:

1. **Disco di Sistema (Interno M.2 NVMe SSD):**
   - 256 GB - 1 TB per il sistema operativo, i database veloci di Home Assistant e i container Docker.
2. **Dischi Dati (Storage NAS):**
   - **Alloggiamento interno SATA 2.5":** Quasi tutti i mini PC consentono di inserire un secondo disco SSD o HDD da 2.5" all'interno.
   - **Hard Disk esterni USB 3.2 / Box DAS multi-disco:** Se possiedi già hard disk da 3.5" (ad esempio quelli dello ZyXEL), puoi inserirli in un box esterno con alimentatore dedicato (*DAS - Direct Attached Storage* a 2 o 4 vani) collegato via USB 3.0 al Mini PC.
   - **Mantenere lo ZyXEL:** In alternativa, puoi continuare a tenere lo ZyXEL come puro archivio dati di rete e montarlo su Home Assistant.

---

## 3. Le 3 Modalità di Installazione Consigliate

### Metodo A: Proxmox VE (La scelta d'eccellenza per versatilità)
- **Come funziona:** Sul Mini PC si installa **Proxmox VE** (un sistema base Linux gratuito e leggero per gestire Macchine Virtuali e Container).
- **All'interno crei:**
  - **VM 1:** *Home Assistant OS (HAOS)* nativo (con tutti i backup automatici, store degli add-on e aggiornamenti a un clic).
  - **VM 2 o Container LXC:** Sistema NAS dedicato a scelta:
    - **OpenMediaVault (OMV)** o **TrueNAS SCALE** (con interfaccia web completa per gestire utenti, cartelle condivise, RAID, quote e permessi).
  - **Container LXC aggiuntivi (opzionali):**
    - *Plex / Jellyfin* (il tuo Netflix personale per film, serie TV e foto di famiglia).
    - *Pi-hole / AdGuard Home* (per bloccare le pubblicità su tutti i dispositivi di casa).
    - *qBittorrent* o *Transmission* con interfaccia web.

### Metodo B: Home Assistant OS + Add-on "Samba NAS" (La scelta più semplice)
- Installi direttamente **Home Assistant OS** sul Mini PC.
- Dallo store interno degli Add-on installi con 1 clic **Samba share** e colleghi il disco esterno.
- Configuri le cartelle condivise (es. `Musica`, `Video`, `Documenti`, `Backup`).
- **Pro:** Nessuna complessità sistemistica, un solo pannello di controllo.
- **Contro:** Meno avanzato rispetto a un vero sistema NAS (niente RAID software complesso o gestione avanzata di snapshot ZFS).

### Metodo C: Debian Linux + Docker + Condivisione SMB nativa
- Installi Debian o Ubuntu Server.
- Configuri la condivisione Samba/NFS per i file.
- Esegui Home Assistant e tutti i servizi in container Docker tramite il `docker-compose.yml` del nostro progetto.
