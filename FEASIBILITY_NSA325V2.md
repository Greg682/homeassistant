# Studio di Fattibilità: Home Assistant su ZyXEL NSA325 v2

## 1. Specifiche Hardware dello ZyXEL NSA325 v2
- **Processore (CPU):** Marvell Kirkwood 88F6282 a 1.6 GHz (architettura **ARMv5TE / armel**, single core a 32-bit).
- **Memoria RAM:** 512 MB DDR3 (non espandibile).
- **Sistema Operativo nativo:** Linux embedded ZyXEL (kernel 2.6.x / 3.x obsoleto) con interfaccia proprietaria.
- **Rete locale:** Indirizzo IP assegnato `192.168.1.50`.

---

## 2. Analisi di Compatibilità con Home Assistant Moderno

| Requisito Home Assistant | Requisito Minimo Attuale (2024-2026) | ZyXEL NSA325 v2 | Esito |
| :--- | :--- | :--- | :--- |
| **Architettura CPU** | x86_64 (amd64) oppure ARMv8 / aarch64 (64-bit) | **ARMv5TE (32-bit antico)** | ❌ **Incompatibile** |
| **Supporto Docker** | Kernel Linux 5.x+ moderno con cgroups v2 | Kernel obsoleto, Docker ha rimosso ARMv5 | ❌ **Non supportato** |
| **Memoria RAM** | Minimo 2 GB (consigliati 4 GB) | **512 MB** totali | ❌ **Insufficiente** (OOM crash) |
| **Python & Dipendenze** | Python 3.12+ con moduli compilati in Rust | Mancanza di binari Rust e risorse per compilare | ❌ **Impossibile** |

### Dettaglio Tecnico:
1. **Assenza di Immagini Docker:** I repository ufficiali di Home Assistant pubblicano immagini solo per `linux/amd64`, `linux/arm64` e residuo `linux/armv7`. Non esiste alcuna immagine per architetture ARMv5 (armel).
2. **Consumo di RAM:** Home Assistant all'avvio consuma tra i 400MB e gli 800MB di RAM solo per il core. Con integrazioni come Tuya, Alexa e il database di registrazione degli stati (SQLite), 512MB porterebbero al crash immediato per esaurimento memoria (Out-Of-Memory Killer).
3. **Firmware:** Il firmware stock di ZyXEL non include Docker né un gestore pacchetti moderno. Anche installando Debian Kirkwood via U-Boot (modding avanzato), le limitazioni di CPU e RAM renderebbero Home Assistant inutilizzabile.

---

## 3. Ruolo Ottimale dello ZyXEL NSA325 v2 nel Tuo Ecosistema

Anche se il NAS non può eseguire il motore di Home Assistant, può svolgere un compito fondamentale:
- **Storage Centralizzato di Backup:** Home Assistant può essere configurato per esportare automaticamente ogni notte il backup completo del sistema (istantanee `.tar`) su una cartella condivisa **Samba (SMB) o NFS** del tuo ZyXEL NSA325 v2 (`\\192.168.1.50\backup`).
- In caso di guasto dell'hardware principale, ripristini l'intero sistema in 3 minuti.

---

## 4. Hardware Consigliato per Eseguire Home Assistant 24/7

Per avere un server Home Assistant stabile, veloce, a bassissimo consumo energetico (da lasciare acceso 24/7):

1. **Mini PC x86-64 (La scelta migliore e più economica):**
   - Modelli basati su **Intel N100 / N95** o Thin Client usati / ricondizionati (**Dell Wyse 5070**, **HP T630**, **Lenovo ThinkCentre Tiny**).
   - Costo: tra **50€ e 120€** su eBay / Amazon.
   - RAM: 8 GB o 16 GB, disco SSD NVMe / SATA.
   - Consumo: **solo 4 - 8 Watt** (praticamente come una lampadina LED, circa 10-15€ l'anno di corrente).
   - Vantaggio: Supporta **Home Assistant OS (HAOS)** nativo, con gestione Add-on a 1 click (Zigbee, Mosquitto, Cloudflare, ecc.).

2. **Raspberry Pi 4 o 5 (da 4GB di RAM):**
   - Molto diffuso, ma richiede acquisto di case, alimentatore e preferibilmente SSD USB (le microSD tendono a corrompersi con i log continui). Spesso costa quanto o più di un Mini PC Intel ricondizionato.

3. **PC Windows attuale (per iniziare subito a costo zero):**
   - Puoi avviare e testare Home Assistant immediatamente sul tuo PC tramite **VirtualBox** (con l'immagine HAOS ufficiale) o tramite **Docker Desktop / WSL2** usando il `docker-compose.yml` fornito in questo progetto.
