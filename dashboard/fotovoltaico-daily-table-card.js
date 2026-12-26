/*
 * fotovoltaico-daily-table-card.js
 * Tabella interattiva della produzione giornaliera fotovoltaica (SMA Sunny Boy).
 * - Parte dal mese corrente mostrando i giorni a ritroso (da oggi al 1° del mese).
 * - Frecce ◀ / ▶ per navigare mese precedente / mese successivo lungo tutto lo storico
 *   permanente di Home Assistant (recorder/statistics_during_period, dal 2023 in poi).
 * - Integra in tempo reale sensor.sunnyboy_energia_oggi per il giorno corrente.
 */

const MESI_IT = [
  "Gennaio",
  "Febbraio",
  "Marzo",
  "Aprile",
  "Maggio",
  "Giugno",
  "Luglio",
  "Agosto",
  "Settembre",
  "Ottobre",
  "Novembre",
  "Dicembre",
];

const GIORNI_IT = ["Dom", "Lun", "Mar", "Mer", "Gio", "Ven", "Sab"];

class FotovoltaicoDailyTableCard extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._entity = "sensor.sunnyboy_energia_totale";
    this._todayEntity = "sensor.sunnyboy_energia_oggi";
    this._title = "Produzione Giornaliera per Mese";

    const now = new Date();
    this._viewYear = now.getFullYear();
    this._viewMonth = now.getMonth(); // 0-11
    this._minYear = 2023;
    this._minMonth = 1; // Febbraio 2023 (inizio storico importato)

    this._rows = [];
    this._loading = false;
    this._error = "";
    this._loadedKey = "";
    this._lastTodayVal = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._entity = this._config.entity || "sensor.sunnyboy_energia_totale";
    this._todayEntity = this._config.today_entity || "sensor.sunnyboy_energia_oggi";
    this._title = this._config.title || "Produzione Giornaliera per Mese";
    if (this.isConnected) {
      this._render();
    }
  }

  connectedCallback() {
    this._render();
    if (this._hass) {
      this._loadMonth(false);
    }
  }

  set hass(hass) {
    this._hass = hass;
    const key = `${this._viewYear}-${this._viewMonth}`;
    if (this._loadedKey !== key) {
      this._loadMonth(false);
      return;
    }
    // Se stiamo guardando il mese corrente e cambia Energia Oggi, aggiorna la riga di oggi live
    if (this._isCurrentMonth() && hass && hass.states) {
      const st = hass.states[this._todayEntity];
      const liveVal = st && st.state !== "unknown" && st.state !== "unavailable" ? parseFloat(st.state) : null;
      if (liveVal !== null && !Number.isNaN(liveVal) && liveVal !== this._lastTodayVal) {
        this._lastTodayVal = liveVal;
        this._applyLiveToday();
        this._render();
      }
    }
  }

  getCardSize() {
    return Math.max(6, Math.min(18, Math.ceil((this._rows.length || 10) / 2) + 3));
  }

  _isCurrentMonth() {
    const now = new Date();
    return this._viewYear === now.getFullYear() && this._viewMonth === now.getMonth();
  }

  _canGoPrev() {
    return (
      this._viewYear > this._minYear ||
      (this._viewYear === this._minYear && this._viewMonth > this._minMonth)
    );
  }

  _canGoNext() {
    const now = new Date();
    return (
      this._viewYear < now.getFullYear() ||
      (this._viewYear === now.getFullYear() && this._viewMonth < now.getMonth())
    );
  }

  _goPrev() {
    if (!this._canGoPrev()) return;
    if (this._viewMonth === 0) {
      this._viewYear -= 1;
      this._viewMonth = 11;
    } else {
      this._viewMonth -= 1;
    }
    this._loadMonth(true);
  }

  _goNext() {
    if (!this._canGoNext()) return;
    if (this._viewMonth === 11) {
      this._viewYear += 1;
      this._viewMonth = 0;
    } else {
      this._viewMonth += 1;
    }
    this._loadMonth(true);
  }

  _goCurrent() {
    const now = new Date();
    this._viewYear = now.getFullYear();
    this._viewMonth = now.getMonth();
    this._loadMonth(true);
  }

  _formatNum(val) {
    if (val === null || val === undefined || Number.isNaN(val)) return "—";
    return Number(val).toFixed(2).replace(".", ",");
  }

  _pad2(n) {
    return n < 10 ? `0${n}` : `${n}`;
  }

  _getLiveTodayKwh() {
    if (!this._hass || !this._hass.states) return null;
    const st = this._hass.states[this._todayEntity];
    if (!st || st.state === "unknown" || st.state === "unavailable") return null;
    const v = parseFloat(st.state);
    return Number.isNaN(v) || v < 0 ? null : v;
  }

  _applyLiveToday() {
    if (!this._isCurrentMonth() || !this._rows.length) return;
    const now = new Date();
    const todayDay = now.getDate();
    const liveVal = this._getLiveTodayKwh();
    if (liveVal === null) return;
    for (const r of this._rows) {
      if (r.day === todayDay) {
        r.kwh = r.kwh === null ? liveVal : Math.max(r.kwh, liveVal);
        r.isLive = true;
        break;
      }
    }
  }

  async _loadMonth(force) {
    if (!this._hass || !this._hass.callWS) return;
    const key = `${this._viewYear}-${this._viewMonth}`;
    if (!force && this._loadedKey === key) return;

    this._loadedKey = key;
    this._loading = true;
    this._error = "";
    this._render();

    const year = this._viewYear;
    const month = this._viewMonth;
    const now = new Date();
    const isCur = year === now.getFullYear() && month === now.getMonth();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const lastDay = isCur ? now.getDate() : daysInMonth;

    // Margine di ±1 giorno attorno al mese per evitare tagli su cambi ora legale/solare
    const startDt = new Date(year, month, 0, 0, 0, 0, 0);
    const endDt = new Date(year, month + 1, 2, 0, 0, 0, 0);

    try {
      const res = await this._hass.callWS({
        type: "recorder/statistics_during_period",
        start_time: startDt.toISOString(),
        end_time: endDt.toISOString(),
        statistic_ids: [this._entity],
        period: "day",
        types: ["change", "state"],
      });

      const statsList = (res && res[this._entity]) || [];
      const dayMap = {};

      for (const item of statsList) {
        if (item.start === undefined || item.start === null) continue;
        const startMs =
          typeof item.start === "number" ? item.start : Date.parse(item.start);
        // +3 ore per evitare slittamenti attorno a mezzanotte nei cambi ora legale/solare
        const d = new Date(startMs + 3 * 3600 * 1000);
        if (d.getFullYear() === year && d.getMonth() === month) {
          const dayNum = d.getDate();
          const chg =
            item.change !== null && item.change !== undefined
              ? Math.max(0, Number(item.change))
              : null;
          if (chg !== null && !Number.isNaN(chg)) {
            dayMap[dayNum] = chg;
          }
        }
      }

      // Costruisce la tabella A RITROSO: da oggi (o ultimo giorno del mese) fino al 1° del mese
      const rows = [];
      for (let day = lastDay; day >= 1; day--) {
        const dt = new Date(year, month, day);
        const weekday = GIORNI_IT[dt.getDay()];
        const kwh = Object.prototype.hasOwnProperty.call(dayMap, day)
          ? dayMap[day]
          : null;
        rows.push({
          day,
          weekday,
          dateLabel: `${this._pad2(day)}/${this._pad2(month + 1)}/${year}`,
          kwh,
          isToday: isCur && day === now.getDate(),
          isLive: false,
        });
      }

      this._rows = rows;
      if (isCur) {
        this._lastTodayVal = this._getLiveTodayKwh();
        this._applyLiveToday();
      }
    } catch (err) {
      console.error("fotovoltaico-daily-table-card error:", err);
      this._error = "Impossibile caricare lo storico dal database Home Assistant.";
      this._rows = [];
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  _render() {
    const monthLabel = `${MESI_IT[this._viewMonth]} ${this._viewYear}`;
    const canPrev = this._canGoPrev();
    const canNext = this._canGoNext();
    const isCur = this._isCurrentMonth();

    // Calcola statistiche riepilogative del mese visualizzato
    let totalKwh = 0;
    let validDays = 0;
    let maxKwh = 0;
    for (const r of this._rows) {
      if (r.kwh !== null && !Number.isNaN(r.kwh)) {
        totalKwh += r.kwh;
        validDays += 1;
        if (r.kwh > maxKwh) maxKwh = r.kwh;
      }
    }
    const avgKwh = validDays > 0 ? totalKwh / validDays : 0;

    let contentHtml = "";
    if (this._loading) {
      contentHtml = `<div class="fdt-msg">Caricamento dati di ${this._esc(monthLabel)}...</div>`;
    } else if (this._error) {
      contentHtml = `<div class="fdt-err">${this._esc(this._error)}</div>`;
    } else if (!this._rows.length) {
      contentHtml = `<div class="fdt-msg">Nessun dato disponibile per ${this._esc(monthLabel)}.</div>`;
    } else {
      const trs = this._rows
        .map((r) => {
          const pct =
            maxKwh > 0 && r.kwh !== null
              ? Math.max(2, Math.min(100, Math.round((r.kwh / maxKwh) * 100)))
              : 0;
          const valStr = r.kwh !== null ? `${this._formatNum(r.kwh)} kWh` : "—";
          const todayBadge = r.isToday ? `<span class="fdt-today-badge">OGGI</span>` : "";
          const rowCls = r.isToday ? "fdt-row fdt-row-today" : "fdt-row";
          const barColor =
            r.kwh !== null && maxKwh > 0 && r.kwh >= maxKwh * 0.75
              ? "#2e7d32"
              : r.kwh !== null && r.kwh >= maxKwh * 0.35
                ? "#f57c00"
                : "#90a4ae";

          return `
            <tr class="${rowCls}">
              <td class="fdt-col-day">
                <span class="fdt-wd">${r.weekday}</span>
                <span class="fdt-dt">${r.dateLabel}</span>
                ${todayBadge}
              </td>
              <td class="fdt-col-bar">
                <div class="fdt-bar-bg">
                  <div class="fdt-bar-fill" style="width:${pct}%;background:${barColor};"></div>
                </div>
              </td>
              <td class="fdt-col-val">${valStr}</td>
            </tr>
          `;
        })
        .join("");

      contentHtml = `
        <div class="fdt-summary">
          <div class="fdt-stat">
            <div class="fdt-stat-lbl">Totale Mese</div>
            <div class="fdt-stat-val">${this._formatNum(totalKwh)} kWh</div>
          </div>
          <div class="fdt-stat">
            <div class="fdt-stat-lbl">Media / Giorno</div>
            <div class="fdt-stat-val">${this._formatNum(avgKwh)} kWh</div>
          </div>
          <div class="fdt-stat">
            <div class="fdt-stat-lbl">Giorno Migliore</div>
            <div class="fdt-stat-val">${this._formatNum(maxKwh)} kWh</div>
          </div>
        </div>
        <div class="fdt-table-wrap">
          <table class="fdt-table">
            <thead>
              <tr>
                <th>Giorno</th>
                <th>Andamento</th>
                <th style="text-align:right;">Produzione</th>
              </tr>
            </thead>
            <tbody>
              ${trs}
            </tbody>
          </table>
        </div>
      `;
    }

    this.innerHTML = `
      <style>
        .fdt-card {
          padding: 16px;
        }
        .fdt-title {
          font-size: 1.2rem;
          font-weight: 600;
          color: var(--primary-text-color);
          margin-bottom: 12px;
        }
        .fdt-nav {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-bottom: 12px;
          background: rgba(128,128,128,0.08);
          padding: 8px 10px;
          border-radius: 12px;
        }
        .fdt-nav-btn {
          width: 42px;
          height: 38px;
          border-radius: 10px;
          border: 1px solid var(--divider-color, rgba(128,128,128,0.35));
          background: var(--card-background-color);
          color: var(--primary-text-color);
          font-size: 1.15rem;
          font-weight: 700;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: background 0.15s ease;
        }
        .fdt-nav-btn:hover:not(:disabled) {
          background: rgba(25, 118, 210, 0.14);
          border-color: #1976d2;
        }
        .fdt-nav-btn:disabled {
          opacity: 0.35;
          cursor: not-allowed;
        }
        .fdt-nav-center {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 3px;
          flex: 1;
        }
        .fdt-month-name {
          font-size: 1.08rem;
          font-weight: 700;
          color: var(--primary-text-color);
        }
        .fdt-today-jump {
          background: rgba(25, 118, 210, 0.12);
          color: #1976d2;
          border: 1px solid rgba(25, 118, 210, 0.35);
          border-radius: 999px;
          padding: 2px 10px;
          font-size: 0.75rem;
          font-weight: 600;
          cursor: pointer;
        }
        .fdt-summary {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 8px;
          margin-bottom: 12px;
        }
        .fdt-stat {
          background: rgba(128,128,128,0.08);
          border-radius: 10px;
          padding: 8px 6px;
          text-align: center;
        }
        .fdt-stat-lbl {
          font-size: 0.74rem;
          color: var(--secondary-text-color);
          margin-bottom: 2px;
        }
        .fdt-stat-val {
          font-size: 0.96rem;
          font-weight: 700;
          color: var(--primary-text-color);
        }
        .fdt-table-wrap {
          overflow-x: auto;
        }
        .fdt-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 0.9rem;
        }
        .fdt-table thead th {
          text-align: left;
          padding: 7px 6px;
          font-size: 0.78rem;
          text-transform: uppercase;
          letter-spacing: 0.4px;
          color: var(--secondary-text-color);
          border-bottom: 2px solid var(--divider-color, rgba(128,128,128,0.25));
        }
        .fdt-row td {
          padding: 8px 6px;
          border-bottom: 1px solid var(--divider-color, rgba(128,128,128,0.16));
          vertical-align: middle;
        }
        .fdt-row-today {
          background: rgba(46, 125, 50, 0.08);
        }
        .fdt-col-day {
          white-space: nowrap;
        }
        .fdt-wd {
          display: inline-block;
          width: 30px;
          font-size: 0.78rem;
          font-weight: 700;
          color: var(--secondary-text-color);
          text-transform: uppercase;
        }
        .fdt-dt {
          font-weight: 600;
          color: var(--primary-text-color);
        }
        .fdt-today-badge {
          margin-left: 6px;
          padding: 1px 6px;
          border-radius: 999px;
          background: #2e7d32;
          color: #ffffff;
          font-size: 0.68rem;
          font-weight: 700;
          vertical-align: middle;
        }
        .fdt-col-bar {
          width: 34%;
          min-width: 60px;
        }
        .fdt-bar-bg {
          width: 100%;
          height: 9px;
          border-radius: 999px;
          background: rgba(128,128,128,0.16);
          overflow: hidden;
        }
        .fdt-bar-fill {
          height: 100%;
          border-radius: 999px;
          transition: width 0.25s ease;
        }
        .fdt-col-val {
          text-align: right;
          font-weight: 700;
          white-space: nowrap;
          color: var(--primary-text-color);
        }
        .fdt-msg {
          text-align: center;
          padding: 22px 10px;
          color: var(--secondary-text-color);
        }
        .fdt-err {
          text-align: center;
          padding: 16px;
          color: #d32f2f;
          background: rgba(211,47,47,0.08);
          border-radius: 10px;
        }
      </style>
      <ha-card class="fdt-card">
        <div class="fdt-title">${this._esc(this._title)}</div>
        <div class="fdt-nav">
          <button class="fdt-nav-btn" id="fdt-prev" title="Mese precedente" ${canPrev ? "" : "disabled"}>◀</button>
          <div class="fdt-nav-center">
            <div class="fdt-month-name">${this._esc(monthLabel)}</div>
            ${!isCur ? `<button class="fdt-today-jump" id="fdt-today">Torna al mese attuale</button>` : ""}
          </div>
          <button class="fdt-nav-btn" id="fdt-next" title="Mese successivo" ${canNext ? "" : "disabled"}>▶</button>
        </div>
        ${contentHtml}
      </ha-card>
    `;

    const prevBtn = this.querySelector("#fdt-prev");
    const nextBtn = this.querySelector("#fdt-next");
    const todayBtn = this.querySelector("#fdt-today");
    if (prevBtn) prevBtn.addEventListener("click", () => this._goPrev());
    if (nextBtn) nextBtn.addEventListener("click", () => this._goNext());
    if (todayBtn) todayBtn.addEventListener("click", () => this._goCurrent());
  }
}

if (!customElements.get("fotovoltaico-daily-table-card")) {
  customElements.define("fotovoltaico-daily-table-card", FotovoltaicoDailyTableCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "fotovoltaico-daily-table-card",
  name: "Tabella Produzione Giornaliera Fotovoltaico",
  description: "Tabella navigabile mese per mese a ritroso dal giorno corrente al 1° del mese",
});
