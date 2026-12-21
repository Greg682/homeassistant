# Progetto Home Assistant - Domotica & Gestione Colonnina WOUEJ

Benvenuto nel progetto **Home Assistant** per la gestione domotica centralizzata, il controllo della stazione di ricarica EV WOUEJ 7kW e l'integrazione con Amazon Alexa e accesso remoto.

---

## 📁 Struttura del Progetto

```text
E:\Antigravity\HomeAssistant\
│
├── README.md                      # Questo documento: panoramica e avvio
├── FEASIBILITY_NSA325V2.md        # Analisi tecnica di fattibilità su ZyXEL NSA325 v2
├── docker-compose.yml             # Configurazione Docker Compose per avviare HA su qualsiasi host
├── config/
│   ├── configuration.yaml         # Configurazione principale di Home Assistant
│   ├── automations.yaml           # Automazioni (es. gestione potenza ricarica auto)
│   ├── scripts.yaml               # Script personalizzati
│   └── scenes.yaml                # Scenari di illuminazione e carichi
│
├── integrations/
│   ├── tuya_wallbox.md            # Guida e configurazione per Wallbox WOUEJ (Slider 6A-32A)
│   └── alexa_setup.md             # Integrazione comandi vocali con Amazon Alexa
│
└── remote_access/
    └── remote_access_guide.md     # Accesso da remoto sicuro (Cloudflare Tunnel, Tailscale, Nabu Casa)
```

---

## 🎯 Obiettivi Principali del Progetto

1. **Controllo Colonnina WOUEJ 7kW:**
   - Creazione di un'entità `number` con **slider continuo da 6A a 32A (step 1A)** per superare la limitazione dell'app Smart Life (16A, 24A, 32A).
   - Controllo dello stato di carica, energia erogata (kWh), tensione e temperatura.
   - Possibilità di gestire la potenza in base ai consumi di casa (evitando il distacco del contatore) o alla produzione fotovoltaica.

2. **Integrazione con Alexa:**
   - Controllo vocale di luci, prese, termostati e stato/corrente della colonnina di ricarica (*"Alexa, imposta corrente di ricarica a 10 Ampere"*).

3. **Accesso da Remoto Sicuro:**
   - Accesso all'interfaccia da smartphone o PC fuori casa senza aprire porte sul router (Zero Trust tramite Cloudflare Tunnel o Tailscale VPN).

4. **Hardware e Architettura:**
   - Analisi della fattibilità del NAS ZyXEL NSA325 v2 (vedi `FEASIBILITY_NSA325V2.md`).
