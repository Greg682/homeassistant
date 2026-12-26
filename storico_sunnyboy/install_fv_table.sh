#!/bin/bash
set -e

PKG_DIR="/tmp/fv_table_deploy"
HA_DIR="/opt/homeassistant"

echo "[1/4] Copia file Home Assistant (Fotovoltaico tabella mensile)..."
mkdir -p "$HA_DIR/dashboards" "$HA_DIR/www"
cp "$PKG_DIR/configuration.yaml" "$HA_DIR/configuration.yaml"
cp "$PKG_DIR/fotovoltaico.yaml" "$HA_DIR/dashboards/fotovoltaico.yaml"
cp "$PKG_DIR/fotovoltaico-daily-table-card.js" "$HA_DIR/www/fotovoltaico-daily-table-card.js"

echo "[2/4] Arresto Home Assistant per registrazione risorsa Lovelace..."
docker stop homeassistant
python3 - << 'PYEOF'
import json, os, uuid
p = "/opt/homeassistant/.storage/lovelace_resources"
if os.path.exists(p):
    data = json.load(open(p, "r", encoding="utf-8"))
else:
    data = {"version": 1, "minor_version": 1, "key": "lovelace_resources", "data": {"items": []}}
items = data.setdefault("data", {}).setdefault("items", [])
target_url = "/local/fotovoltaico-daily-table-card.js?v=1"
items = [it for it in items if "fotovoltaico-daily-table-card.js" not in it.get("url", "")]
items.append({"id": uuid.uuid4().hex, "type": "module", "url": target_url})
data["data"]["items"] = items
with open(p, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2)
print("[OK] Registrata risorsa Lovelace:", target_url)
PYEOF

echo "[3/4] Avvio container Home Assistant..."
docker start homeassistant

echo "[4/4] Attesa avvio Home Assistant (max 45s)..."
for i in $(seq 1 45); do
  if curl -s -o /dev/null http://127.0.0.1:8123/api/ ; then
    echo "Home Assistant pronto dopo ${i}s!"
    break
  fi
  sleep 1
done

echo ""
echo "=== INSTALLAZIONE TABELLA FOTOVOLTAICO COMPLETATA! ==="
