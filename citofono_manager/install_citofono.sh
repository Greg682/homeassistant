#!/bin/bash
set -e

PKG_DIR="/tmp/citofono_deploy"
HA_DIR="/opt/homeassistant"

echo "[1/5] Creazione cartella archivio e copia file Home Assistant..."
mkdir -p "$HA_DIR/www/citofono_archivio" "$HA_DIR/dashboards"
cp "$PKG_DIR/configuration.yaml" "$HA_DIR/configuration.yaml"
cp "$PKG_DIR/scripts.yaml" "$HA_DIR/scripts.yaml"
cp "$PKG_DIR/videocitofono.yaml" "$HA_DIR/dashboards/videocitofono.yaml"
cp "$PKG_DIR/citofono-archive-card.js" "$HA_DIR/www/citofono-archive-card.js"

echo "[1b/5] Arresto Home Assistant per registrazione risorsa Lovelace..."
docker stop homeassistant
python3 - << 'PYEOF'
import json, os, uuid
p = "/opt/homeassistant/.storage/lovelace_resources"
if os.path.exists(p):
    data = json.load(open(p, "r", encoding="utf-8"))
else:
    data = {"version": 1, "minor_version": 1, "key": "lovelace_resources", "data": {"items": []}}
items = data.setdefault("data", {}).setdefault("items", [])
target_url = "/local/citofono-archive-card.js?v=2"
items = [it for it in items if "citofono-archive-card.js" not in it.get("url", "")]
items.append({"id": uuid.uuid4().hex, "type": "module", "url": target_url})
data["data"]["items"] = items
with open(p, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
print("[OK] Registrata risorsa Lovelace:", target_url)
PYEOF

echo "[2/5] Installazione demone citofono_manager.py e servizio systemd..."
cp "$PKG_DIR/citofono_manager.py" "$HA_DIR/citofono_manager.py"
chmod +x "$HA_DIR/citofono_manager.py"
cp "$PKG_DIR/citofono-manager.service" /etc/systemd/system/citofono-manager.service
systemctl daemon-reload
systemctl enable citofono-manager.service

echo "[3/5] Avvio container Home Assistant..."
docker start homeassistant

echo "[4/5] Attesa avvio Home Assistant (max 45s)..."
for i in $(seq 1 45); do
  if curl -s -o /dev/null http://127.0.0.1:8123/api/ ; then
    echo "Home Assistant pronto dopo ${i}s!"
    break
  fi
  sleep 1
done

echo "[5/5] Avvio citofono-manager.service..."
systemctl restart citofono-manager.service
sleep 2
systemctl --no-pager -l status citofono-manager.service | head -n 15

echo ""
echo "=== INSTALLAZIONE VIDEOCITOFONO COMPLETATA CON SUCCESSO! ==="
