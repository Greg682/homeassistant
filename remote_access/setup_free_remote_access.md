# Guida: Accesso Remoto Gratuito da Smartphone (Zero Trust & Nessuna Porta Aperta)

Per controllare la ricarica dell'auto e la domotica dallo smartphone quando sei fuori casa a **costo zero (0€)** e con **massima sicurezza**, il metodo standard è **Cloudflare Tunnel (Zero Trust)**.

---

## Perché NON aprire porte sul router (Port Forwarding):
Aprire la porta 8123 del router espone la tua rete di casa a scansioni continue da parte di hacker e bot automatici. Inoltre, se il tuo operatore telefonico usa CGNAT (es. Iliad, Fastweb, Starlink o connessioni 4G/5G), il port forwarding tradizionale non funziona.

---

## Come Funziona Cloudflare Tunnel:
1. Un piccolo connettore (`cloudflared`) gira all'interno di Home Assistant e stabilisce una connessione sicura *in uscita* verso i server Cloudflare.
2. Cloudflare fornisce un certificato SSL (HTTPS) gratuito e protegge il traffico con firewall anti-DDoS.
3. Puoi associare un dominio gratuito (es. con Cloudflare Pages/Workers) o un tuo dominio personale (che costa circa 5-8€ l'anno una volta per tutte).
4. Sull'app Home Assistant per iPhone o Android inserisci l'indirizzo HTTPS generato: potrai controllare la ricarica ovunque tu sia nel mondo in tempo reale.

---

## Alternativa 100% Immediata Senza Dominio: Tailscale VPN
Se non vuoi registrare alcun dominio:
1. Installa l'app **Tailscale** sul dispositivo dove gira Home Assistant e sul tuo smartphone.
2. Entrambi entrano in una VPN privata crittografata punto-punto.
3. Apri l'app Home Assistant sul telefono e ti connetti come se fossi seduto sul divano di casa.
