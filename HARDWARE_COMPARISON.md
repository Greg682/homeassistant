# Valutazione Hardware: Lenovo ThinkCentre M92p Tiny vs Alternative

Analisi dettagliata per l'impiego come server 24/7 (Home Assistant + NAS + Alexa).

---

## 1. Scheda Tecnica del Lenovo ThinkCentre M92p Tiny
- **Processore:** Intel Core i5-3470T (Lanciato a fine 2012, architettura **Ivy Bridge di 3ª generazione**).
- **Core / Thread:** 2 Core fisici / 4 Thread a 2.90 GHz (fino a 3.60 GHz).
- **RAM:** 8 GB DDR3 SODIMM.
- **Disco:** SSD SATA 2.5" da 120 GB (Nessun alloggiamento M.2 NVMe nativo per SSD ultra-veloci).
- **GPU integrata:** Intel HD Graphics 2500 (nessun supporto per codec moderni H.265 / HEVC / 4K).
- **Consumo:** Circa **18 - 25 Watt a riposo (idle)** con picchi fino a 40-45 Watt sotto carico.

---

## 2. Funzionerebbe?
**Sì, a livello di pura compatibilità funziona.**
- È un'architettura **x86_64** standard.
- Ha **8 GB di RAM** (sufficienti per Home Assistant + NAS base).
- Supporta la virtualizzazione **Intel VT-x**.
- Rispetto al tuo vecchio NAS ZyXEL (ARMv5 512MB), questo M92p è infinitamente superiore e può eseguire tranquillamente Home Assistant OS, Proxmox o Docker.

---

## 3. Perché NON è la scelta migliore se devi acquistarlo oggi?

Se questo PC **non lo possiedi già e devi comprarlo** (anche a 50-70€), ci sono motivi critici per cui conviene orientarsi su un modello più recente:

### A. Consumo Elettrico 24/7 (Costo in bolletta)
Un server domotico e NAS rimane acceso 24 ore su 24, 365 giorni l'anno:
- **Lenovo M92p (3ª gen):** Media ~20 Watt costanti = **~175 kWh/anno** (circa **50 - 55€/anno** di corrente).
- **Mini PC moderno (es. Intel N100 o 6ª/7ª gen T):** Media ~6 - 8 Watt = **~60 kWh/anno** (circa **15 - 18€/anno** di corrente).
- **Risultato:** Un PC più moderno ti fa risparmiare **~35€ all'anno solo di corrente**, ripagando la differenza di acquisto in 1-2 anni.

### B. Solo 2 Core fisici (Dual-Core)
L'i5-3470T ha solo 2 core. Se avvii Home Assistant, la registrazione degli stati della colonnina a 1A, e contemporaneamente trasferisci file pesanti sul NAS o fai girare uno scanner multimediale, la CPU andrà facilmente in affanno.

### C. Espandibilità e Disco
L'M92p accetta solo dischi SATA da 2.5" e RAM DDR3. I modelli leggermente più recenti (dalla 6ª generazione in su) montano slot **M.2 NVMe** (5 volte più veloci per il database di Home Assistant) e lasciano libero il vano SATA per un secondo disco NAS.

---

## 4. Confronto e Alternative Consigliate

| Caratteristica | Lenovo M92p Tiny | Lenovo M700/M900 / HP G2 / Dell 3050 (Consigliato Usato) | Mini PC Intel N100 (Consigliato Nuovo) |
| :--- | :--- | :--- | :--- |
| **Generazione CPU** | 3ª Gen (2012) - i5-3470T | 6ª/7ª Gen (2016-2017) - i5-6500T | 12ª Gen Alder Lake-N (2023) - N100 |
| **Core / Thread** | 2 Core / 4 Thread | **4 Core / 4 Thread** | **4 Core / 4 Thread** |
| **Punteggio PassMark** | ~2.250 | ~4.800 (Doppia potenza) | **~5.600 (Molto più veloce)** |
| **RAM** | DDR3 | DDR4 | DDR4 / DDR5 |
| **Alloggiamenti Dischi** | Solo 1x SATA 2.5" | **1x M.2 NVMe + 1x SATA 2.5"** | **1x M.2 NVMe + 1x SATA 2.5"** |
| **Consumo Medio Idle** | ~20 W | ~10 W | **~6 W** |
| **Transcodifica 4K (Plex/Jellyfin)**| No | Sì (H.265 8-bit) | **Sì (H.265 10-bit, AV1, 4K HDR)** |
| **Fascia di Prezzo** | 40 - 60€ | **60 - 90€ (eBay ricondizionato)**| **110 - 140€ (Nuovo con garanzia)**|

---

## 5. Verdetto Finale

1. **Se lo possiedi già a costo zero (in cantina/cassetto):**  
   Usalo! È una base solida per fare i primi passi, configurare lo slider della ricarica per la tua colonnina WOUEJ e testare Home Assistant ed Alexa senza spendere un centesimo.
2. **Se devi acquistarlo:**  
   **Non comprarlo.** Con una spesa identica o aggiungendo solo 20-30€:
   - Cerca su eBay modelli come **Lenovo ThinkCentre M700 Tiny / M900 Tiny** con **i5-6500T** o **Dell OptiPlex 3050 Micro** (tra 60€ e 85€).
   - Oppure compra su Amazon un Mini PC nuovo con **Intel N100** (es. *Beelink S12 Pro*, *GMKtec G3*, circa 110-130€ in offerta): consuma solo 6W, è silenziosissimo e durerà per i prossimi 10 anni.
