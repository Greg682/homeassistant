# Integrazione Home Assistant + Amazon Alexa (Custom Skill Privata Gratuita)

Questa configurazione permette di comandare la **Wallbox WOUEJ 7kW** via voce con **parametri dinamici** (orario di avvio libero + corrente in Ampere libera tra `6 A` e `32 A`) **senza abbonamenti**, **senza AWS** e **senza aprire porte sul router**.

---

## Architettura Attiva

1. **Amazon Alexa Custom Skill (`ricarica auto`):**
   - Configurata su [Alexa Developer Console](https://developer.amazon.com/alexa/console/ask) in modalità privata (**Test → Development**), visibile solo sui dispositivi Echo dell'account.
   - Modello vocale italiano: `alexa_skill/interaction_model_it.json` (`invocationName: "ricarica auto"`).
   - Endpoint HTTPS (`Default Region`): `https://homeserver.tail6e2be4.ts.net/alexa-wb-7f3a9c`
   - Certificato SSL: *My development endpoint is a sub-domain of a domain that has a wildcard certificate from a certificate authority* (certificato Let's Encrypt automatico di Tailscale Funnel).

2. **Tailscale Funnel sul Nettop (`192.168.1.52`):**
   - Espone pubblicamente **solo** il percorso `/alexa-wb-7f3a9c` inoltrandolo a `http://127.0.0.1:8124`.
   - Tutto il resto di Home Assistant resta nascosto da Internet (`404`) e accessibile privatamente solo via LAN (`http://192.168.1.52:8123`) o VPN Tailscale (`http://100.116.252.4:8123`).

3. **Ponte locale `alexa-bridge.service` (systemd su Debian 12):**
   - Script Python: `/opt/homeassistant/alexa_bridge.py` (copia locale: `alexa_skill/alexa_bridge.py`).
   - File segreto con Token HA (`chmod 600`): `/opt/homeassistant/alexa_bridge.env` (`HA_TOKEN=...`).
   - Servizio systemd `/etc/systemd/system/alexa-bridge.service`: avvio automatico al boot, ascolta solo su `127.0.0.1:8124` e inoltra gli intent a `http://127.0.0.1:8123/api/alexa` aggiungendo `Authorization: Bearer <HA_TOKEN>`.

4. **Home Assistant (`configuration.yaml`):**
   - Blocco `http:` con `use_x_forwarded_for: true` e `trusted_proxies: [127.0.0.1, ::1]` (importato in `.storage/http`).
   - Blocco `alexa:` + `intent_script:` con i 5 intent personalizzati.

---

## Comandi Vocali Disponibili

Puoi usarli sia in forma diretta (*"Alexa, chiedi a ricarica auto..."*) sia in due tempi (*"Alexa, apri ricarica auto"* → poi il comando):

* **Stato attuale:** *"Alexa, chiedi a ricarica auto lo stato"*
* **Imposta corrente (6–32 A):** *"Alexa, chiedi a ricarica auto di impostare la corrente a 18 ampere"*
* **Avvio immediato (corrente attuale):** *"Alexa, chiedi a ricarica auto di avviare la ricarica"*
* **Avvio immediato con Ampere:** *"Alexa, chiedi a ricarica auto di avviare la ricarica a 16 ampere"*
* **Programmazione orario:** *"Alexa, chiedi a ricarica auto di programmare avvio ricarica alle ore 9 e 00"*
* **Programmazione orario + Ampere:** *"Alexa, chiedi a ricarica auto di programmare avvio ricarica alle ore 9 e 00 a 16 ampere"*
* **Arresto / annullamento:** *"Alexa, chiedi a ricarica auto di arrestare la ricarica"*

---

## Manutenzione & Comandi Utili sul Nettop (SSH `root@192.168.1.52`)

* Stato servizio bridge: `systemctl status alexa-bridge`
* Log in diretta del bridge: `journalctl -u alexa-bridge -f`
* Stato Tailscale Funnel: `tailscale funnel status`
* Nota: mantenere **disabilitato** nell'app Alexa il vecchio dispositivo Smart Life `Wall Carica 7KW` per evitare che intercetti i comandi vocali destinati alla Custom Skill.
