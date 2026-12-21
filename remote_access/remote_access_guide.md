# Guida all'Accesso Remoto Sicuro per Home Assistant

Per controllare Home Assistant quando sei fuori casa dallo smartphone o dal browser, ci sono 3 metodologie sicure che **non richiedono di esporre porte aperte non protette sul router**.

---

## Metodo 1: Cloudflare Tunnel (Zero Trust) - *La Scelta Migliore Gratuita*
- **Cosa serve:** Un nome di dominio proprio (costa 5-10€ all'anno su Namecheap, OVH, Cloudflare, oppure un dominio di terzo livello gratuito).
- **Come funziona:**
  - Si installa il connettore `cloudflared` (disponibile come Add-on per Home Assistant o container Docker).
  - Il tunnel stabilisce una connessione crittografata in uscita verso la rete globale di Cloudflare.
  - **Non serve aprire nessuna porta sul router (nessun Port Forwarding)**.
  - Funziona perfettamente anche se hai connessioni sotto **CGNAT** (es. connessioni 4G/5G, Starlink, Fastweb/Iliad senza IP pubblico).
  - Certificato SSL/HTTPS gestito automaticamente da Cloudflare.

---

## Metodo 2: Tailscale / WireGuard (VPN Mesh Privata) - *Gratuito e Ultra-Sicuro*
- **Come funziona:**
  - Si installa l'app Tailscale su Home Assistant e sul proprio smartphone/laptop.
  - Crea una rete VPN punto-punto cifrata invisibile a Internet.
- **Vantaggi:**
  - Non esponi Home Assistant pubblicamente su Internet.
  - Velocissimo, gratuito fino a 100 dispositivi.
- **Svantaggio:**
  - Per connetterti dal cellulare fuori casa devi avere l'app Tailscale attiva in background.

---

## Metodo 3: Nabu Casa (Home Assistant Cloud) - *Zero Configurazione*
- Fornisce un URL crittografato end-to-end gestito direttamente da Home Assistant.
- Risolve con un solo click sia l'accesso da remoto sia l'integrazione con Alexa e Google Assistant.
