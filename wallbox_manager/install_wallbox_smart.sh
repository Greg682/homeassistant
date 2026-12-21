#!/bin/bash
set -e

PKG_DIR="/tmp/wb_smart_deploy"
HA_DIR="/opt/homeassistant"

echo "[1/5] Copia configurazioni Home Assistant (senza toccare DB o altre integrazioni)..."
cp "$PKG_DIR/configuration.yaml" "$HA_DIR/configuration.yaml"
cp "$PKG_DIR/automations.yaml" "$HA_DIR/automations.yaml"
cp "$PKG_DIR/scripts.yaml" "$HA_DIR/scripts.yaml"
mkdir -p "$HA_DIR/dashboards" "$HA_DIR/www"
cp "$PKG_DIR/ricarica_auto.yaml" "$HA_DIR/dashboards/ricarica_auto.yaml"
cp "$PKG_DIR/group-panel-card.js" "$HA_DIR/www/group-panel-card.js"

echo "[2/5] Installazione demone wallbox_manager.py e servizio systemd..."
cp "$PKG_DIR/wallbox_manager.py" "$HA_DIR/wallbox_manager.py"
chmod +x "$HA_DIR/wallbox_manager.py"
cp "$PKG_DIR/wallbox-manager.service" /etc/systemd/system/wallbox-manager.service
systemctl daemon-reload
systemctl enable wallbox-manager.service

echo "[3/5] Riavvio container Home Assistant..."
docker restart homeassistant

echo "[4/5] Attesa avvio Home Assistant (max 45s)..."
for i in $(seq 1 45); do
  if curl -s -o /dev/null http://127.0.0.1:8123/api/ ; then
    echo "Home Assistant pronto dopo ${i}s!"
    break
  fi
  sleep 1
done

echo "[5/5] Avvio wallbox-manager.service..."
systemctl restart wallbox-manager.service
sleep 2
systemctl --no-pager -l status wallbox-manager.service | head -n 15

echo ""
echo "=== INSTALLAZIONE COMPLETATA CON SUCCESSO! ==="
