import os
import tarfile
import shutil

workspace = r'E:\Antigravity\HomeAssistant'
staging_dir = os.path.join(workspace, 'staging_nettop')

if os.path.exists(staging_dir):
    shutil.rmtree(staging_dir)
os.makedirs(staging_dir, exist_ok=True)

# 1. Copia file YAML di configurazione
for f in ['configuration.yaml', 'automations.yaml', 'scripts.yaml']:
    src = os.path.join(workspace, 'config', f)
    dst = os.path.join(staging_dir, f)
    shutil.copy2(src, dst)
    print(f"Copiato {f}")

# 2. scenes.yaml
with open(os.path.join(staging_dir, 'scenes.yaml'), 'w', encoding='utf-8') as f:
    f.write("# Scene Home Assistant\n[]\n")

# 3. Dashboards
dash_dir = os.path.join(staging_dir, 'dashboards')
os.makedirs(dash_dir, exist_ok=True)
shutil.copy2(os.path.join(workspace, 'dashboard', 'ricarica_auto.yaml'), os.path.join(dash_dir, 'ricarica_auto.yaml'))
print("Copiato ricarica_auto.yaml")

# 4. www / button-card.js
www_dir = os.path.join(staging_dir, 'www')
os.makedirs(www_dir, exist_ok=True)
shutil.copy2(os.path.join(workspace, 'button-card.js'), os.path.join(www_dir, 'button-card.js'))
print("Copiato button-card.js")

# 5. custom_components/tuya_local
cc_dir = os.path.join(staging_dir, 'custom_components', 'tuya_local')
shutil.copytree(os.path.join(workspace, 'tuya_build', 'tuya_local'), cc_dir)
print("Copiato custom_components/tuya_local")

# 6. Crea tar.gz
tar_path = os.path.join(workspace, 'ha_nettop_deploy.tar.gz')
if os.path.exists(tar_path):
    os.remove(tar_path)

with tarfile.open(tar_path, 'w:gz') as tar:
    for item in os.listdir(staging_dir):
        full_item = os.path.join(staging_dir, item)
        tar.add(full_item, arcname=item)

print(f"\n[OK] Archivio creato con successo: {tar_path} ({os.path.getsize(tar_path):,} bytes)")
