/*
 * group-panel-card.js
 * Contenitore leggero nativo per racchiudere più card Home Assistant
 * dentro un unico pannello (<ha-card>) con titolo, separatori opzionali
 * e supporto per blocco/disabilitazione visiva condizionale (es. cavo scollegato).
 */

class GroupPanelCard extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._cards = [];
    this._built = false;
    this._building = false;
  }

  setConfig(config) {
    if (!config || !Array.isArray(config.cards)) {
      throw new Error("group-panel-card: è necessario specificare la lista 'cards'");
    }
    this._config = config;
    this._built = false;
    this._cards = [];
    this._renderSkeleton();
    this._buildChildren();
  }

  set hass(hass) {
    this._hass = hass;
    for (const item of this._cards) {
      if (item && item.el) {
        item.el.hass = hass;
      }
    }
    this._updateDisabledState();
  }

  getCardSize() {
    return (this._config && this._config.cards ? this._config.cards.length * 2 : 3) + 1;
  }

  _renderSkeleton() {
    const title = this._config.title || "";
    const subtitle = this._config.subtitle || "";
    this.innerHTML = `
      <style>
        .gpc-card {
          padding: 16px;
          transition: opacity 0.25s ease, filter 0.25s ease;
        }
        .gpc-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 12px;
        }
        .gpc-title {
          font-size: 1.25rem;
          font-weight: 600;
          color: var(--primary-text-color);
          line-height: 1.3;
        }
        .gpc-subtitle {
          font-size: 0.85rem;
          color: var(--secondary-text-color);
          margin-top: 2px;
        }
        .gpc-lock-banner {
          display: none;
          align-items: center;
          gap: 8px;
          padding: 10px 12px;
          margin-bottom: 12px;
          border-radius: 10px;
          background: rgba(128, 128, 128, 0.16);
          border: 1px dashed rgba(128, 128, 128, 0.45);
          color: var(--secondary-text-color);
          font-size: 0.9rem;
          font-weight: 500;
        }
        .gpc-body {
          display: flex;
          flex-direction: column;
          align-items: stretch;
          gap: 10px;
          width: 100%;
          box-sizing: border-box;
          transition: opacity 0.25s ease, filter 0.25s ease;
        }
        .gpc-body > * {
          display: block;
          width: 100%;
          min-width: 0;
          box-sizing: border-box;
        }
        .gpc-body.gpc-disabled {
          filter: grayscale(100%);
          opacity: 0.42;
          pointer-events: none;
          user-select: none;
        }
        .gpc-section-divider {
          display: flex;
          align-items: center;
          gap: 8px;
          margin: 8px 0 2px 0;
          font-size: 0.85rem;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.5px;
          color: var(--secondary-text-color);
        }
        .gpc-section-divider::after {
          content: "";
          flex: 1;
          height: 1px;
          background: var(--divider-color, rgba(128,128,128,0.25));
        }
      </style>
      <ha-card class="gpc-card">
        ${
          title
            ? `<div class="gpc-header">
                 <div>
                   <div class="gpc-title">${this._escapeHtml(title)}</div>
                   ${subtitle ? `<div class="gpc-subtitle">${this._escapeHtml(subtitle)}</div>` : ""}
                 </div>
               </div>`
            : ""
        }
        <div class="gpc-lock-banner"></div>
        <div class="gpc-body"></div>
      </ha-card>
    `;
  }

  _escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async _buildChildren() {
    if (this._building || this._built || !this._config) return;
    this._building = true;
    try {
      const helpers = await window.loadCardHelpers();
      const body = this.querySelector(".gpc-body");
      if (!body) return;
      body.innerHTML = "";
      this._cards = [];

      for (const cardCfg of this._config.cards) {
        if (cardCfg && cardCfg.type === "section-divider") {
          const div = document.createElement("div");
          div.className = "gpc-section-divider";
          div.textContent = cardCfg.label || "";
          body.appendChild(div);
          continue;
        }
        const el = await helpers.createCardElement(cardCfg);
        if (this._hass) {
          el.hass = this._hass;
        }
        body.appendChild(el);
        this._cards.push({ el, cfg: cardCfg });
      }
      this._built = true;
      this._updateDisabledState();
    } catch (err) {
      console.error("group-panel-card build error:", err);
    } finally {
      this._building = false;
    }
  }

  _updateDisabledState() {
    const dw = this._config && this._config.disabled_when;
    const body = this.querySelector(".gpc-body");
    const banner = this.querySelector(".gpc-lock-banner");
    if (!dw || !body || !banner || !this._hass) return;

    const entityObj = this._hass.states[dw.entity];
    const currentState = entityObj ? entityObj.state : "unavailable";
    let isDisabled = false;

    if (Array.isArray(dw.states)) {
      isDisabled = dw.states.includes(currentState);
    } else if (dw.state !== undefined) {
      isDisabled = currentState === dw.state;
    } else if (dw.state_not !== undefined) {
      isDisabled = currentState !== dw.state_not;
    }

    if (isDisabled) {
      body.classList.add("gpc-disabled");
      banner.style.display = "flex";
      banner.textContent = dw.message || "Collega il cavo all'auto per configurare questo pannello.";
    } else {
      body.classList.remove("gpc-disabled");
      banner.style.display = "none";
    }
  }
}

if (!customElements.get("group-panel-card")) {
  customElements.define("group-panel-card", GroupPanelCard);
}
