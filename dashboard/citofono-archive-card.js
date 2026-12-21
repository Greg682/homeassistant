/*
 * citofono-archive-card.js
 * Galleria interattiva per le registrazioni video/foto del Videocitofono.
 * Legge /local/citofono_archivio/index.json e si aggiorna automaticamente
 * al variare di sensor.archivio_videocitofono.
 * Supporta riproduzione video HTML5, eliminazione singola e svuotamento completo.
 */

class CitofonoArchiveCard extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._lastSig = null;
    this._items = [];
    this._loading = false;
  }

  setConfig(config) {
    this._config = config || {};
    this._entity = this._config.entity || "sensor.archivio_videocitofono";
    this._title = this._config.title || "Archivio Registrazioni Videocitofono";
    if (this.isConnected) {
      this._render();
    }
  }

  connectedCallback() {
    this._render();
    this._fetchArchive();
  }

  set hass(hass) {
    this._hass = hass;
    const stObj = hass && hass.states ? hass.states[this._entity] : null;
    const sig = stObj
      ? `${stObj.state}|${stObj.attributes && stObj.attributes.rev ? stObj.attributes.rev : ""}`
      : "init";
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this._fetchArchive();
    }
  }

  getCardSize() {
    return Math.max(3, this._items.length * 4 + 2);
  }

  async _fetchArchive() {
    if (this._loading) return;
    this._loading = true;
    try {
      const resp = await fetch(`/local/citofono_archivio/index.json?t=${Date.now()}`, {
        cache: "no-store",
      });
      if (resp.ok) {
        const data = await resp.json();
        this._items = Array.isArray(data) ? data : [];
      } else {
        this._items = [];
      }
    } catch (e) {
      this._items = [];
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _deleteOne(id) {
    if (!this._hass) return;
    if (!confirm("Vuoi eliminare questa registrazione dall'archivio?")) return;
    this._hass.callService("mqtt", "publish", {
      topic: "citofono/manager/command",
      payload: `DELETE:${id}`,
    });
  }

  _clearAll() {
    if (!this._hass) return;
    if (!confirm("Vuoi cancellare TUTTE le registrazioni video e foto dall'archivio?")) return;
    this._hass.callService("button", "press", {
      entity_id: "button.cancella_archivio_citofono",
    });
  }

  _esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  _render() {
    const items = this._items || [];
    const headerCount = items.length;

    let bodyHtml = "";
    if (items.length === 0) {
      bodyHtml = `
        <div class="cac-empty">
          Nessuna registrazione presente in archivio.<br>
          <span style="font-size:0.85rem;opacity:0.75;">
            Le clip di movimenti e suonate al cancello appariranno qui automaticamente.
          </span>
        </div>
      `;
    } else {
      bodyHtml = items
        .map((it) => {
          const isRing = it.kind === "ring";
          const badgeClass = isRing ? "cac-badge-ring" : "cac-badge-motion";
          const badgeTxt = isRing ? "🔔 Campanello" : "🚶 Movimento";
          const ts = this._esc(it.ts_str);
          const id = this._esc(it.id);
          const jpgUrl = it.jpg ? `/local/citofono_archivio/${this._esc(it.jpg)}` : "";
          const mp4Url = it.mp4 ? `/local/citofono_archivio/${this._esc(it.mp4)}` : "";
          const statusNote = it.recording ? `<span class="cac-rec">● Registrazione in corso...</span>` : "";

          let mediaHtml = "";
          if (mp4Url && !it.recording) {
            mediaHtml = `
              <video class="cac-video" controls playsinline preload="none" ${jpgUrl ? `poster="${jpgUrl}"` : ""}>
                <source src="${mp4Url}" type="video/mp4">
              </video>
            `;
          } else if (jpgUrl) {
            mediaHtml = `<img class="cac-img" src="${jpgUrl}" alt="Istantanea citofono" loading="lazy">`;
          } else {
            mediaHtml = `<div class="cac-placeholder">Acquisizione media in corso...</div>`;
          }

          return `
            <div class="cac-item">
              <div class="cac-item-head">
                <div class="cac-meta">
                  <span class="cac-badge ${badgeClass}">${badgeTxt}</span>
                  <span class="cac-ts">${ts}</span>
                  ${statusNote}
                </div>
                <button class="cac-del-btn" data-id="${id}" title="Elimina registrazione">🗑️ Elimina</button>
              </div>
              <div class="cac-media">${mediaHtml}</div>
            </div>
          `;
        })
        .join("");
    }

    this.innerHTML = `
      <style>
        .cac-card {
          padding: 16px;
        }
        .cac-top {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          margin-bottom: 14px;
        }
        .cac-title {
          font-size: 1.2rem;
          font-weight: 600;
          color: var(--primary-text-color);
        }
        .cac-count {
          font-size: 0.88rem;
          color: var(--secondary-text-color);
          margin-left: 6px;
        }
        .cac-clear-btn {
          background: #d32f2f;
          color: #ffffff;
          border: none;
          border-radius: 10px;
          padding: 8px 14px;
          font-weight: 700;
          font-size: 0.88rem;
          cursor: pointer;
        }
        .cac-clear-btn:disabled {
          background: #9e9e9e;
          opacity: 0.5;
          cursor: not-allowed;
        }
        .cac-empty {
          text-align: center;
          padding: 28px 14px;
          color: var(--secondary-text-color);
          background: rgba(128,128,128,0.08);
          border-radius: 12px;
        }
        .cac-list {
          display: flex;
          flex-direction: column;
          gap: 14px;
        }
        .cac-item {
          border: 1px solid var(--divider-color, rgba(128,128,128,0.25));
          border-radius: 14px;
          overflow: hidden;
          background: var(--card-background-color);
        }
        .cac-item-head {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding: 10px 12px;
          background: rgba(128,128,128,0.07);
        }
        .cac-meta {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 8px;
        }
        .cac-badge {
          padding: 4px 10px;
          border-radius: 999px;
          font-size: 0.8rem;
          font-weight: 700;
          color: #ffffff;
        }
        .cac-badge-ring {
          background: #d32f2f;
        }
        .cac-badge-motion {
          background: #1976d2;
        }
        .cac-ts {
          font-size: 0.9rem;
          font-weight: 600;
          color: var(--primary-text-color);
        }
        .cac-rec {
          font-size: 0.8rem;
          font-weight: 700;
          color: #e65100;
        }
        .cac-del-btn {
          background: rgba(211,47,47,0.12);
          color: #c62828;
          border: 1px solid rgba(211,47,47,0.35);
          border-radius: 8px;
          padding: 5px 10px;
          font-size: 0.82rem;
          font-weight: 600;
          cursor: pointer;
        }
        .cac-media {
          background: #000000;
          display: flex;
          justify-content: center;
          align-items: center;
        }
        .cac-video, .cac-img {
          width: 100%;
          max-height: 360px;
          display: block;
          object-fit: contain;
        }
        .cac-placeholder {
          color: #cccccc;
          padding: 28px;
          font-size: 0.9rem;
        }
      </style>
      <ha-card class="cac-card">
        <div class="cac-top">
          <div>
            <span class="cac-title">${this._esc(this._title)}</span>
            <span class="cac-count">(${headerCount})</span>
          </div>
          <button class="cac-clear-btn" id="cac-clear-all" ${headerCount === 0 ? "disabled" : ""}>
            🗑️ Cancella tutto l'archivio
          </button>
        </div>
        <div class="cac-list">${bodyHtml}</div>
      </ha-card>
    `;

    const clearBtn = this.querySelector("#cac-clear-all");
    if (clearBtn) {
      clearBtn.addEventListener("click", () => this._clearAll());
    }
    this.querySelectorAll(".cac-del-btn").forEach((btn) => {
      btn.addEventListener("click", () => this._deleteOne(btn.getAttribute("data-id")));
    });
  }
}

if (!customElements.get("citofono-archive-card")) {
  customElements.define("citofono-archive-card", CitofonoArchiveCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "citofono-archive-card",
  name: "Archivio Videocitofono",
  description: "Galleria video/foto cancellabile del videocitofono",
});
