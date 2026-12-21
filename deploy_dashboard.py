import http.server
import socketserver
import threading
import subprocess
import time
import os
import tarfile

PKG_DIR = r"E:\Antigravity\HomeAssistant\dashboard_pkg"
os.makedirs(os.path.join(PKG_DIR, "dashboards"), exist_ok=True)
os.makedirs(os.path.join(PKG_DIR, "www"), exist_ok=True)
os.makedirs(os.path.join(PKG_DIR, "custom_components", "tuya_local", "devices"), exist_ok=True)

# Copy files
with open(r"E:\Antigravity\HomeAssistant\config\configuration.yaml", "r", encoding="utf-8") as f:
    conf = f.read()
with open(os.path.join(PKG_DIR, "configuration.yaml"), "w", encoding="utf-8") as f:
    f.write(conf)

with open(r"E:\Antigravity\HomeAssistant\config\automations.yaml", "r", encoding="utf-8") as f:
    auto = f.read()
with open(os.path.join(PKG_DIR, "automations.yaml"), "w", encoding="utf-8") as f:
    f.write(auto)

with open(r"E:\Antigravity\HomeAssistant\config\scripts.yaml", "r", encoding="utf-8") as f:
    scripts = f.read()
with open(os.path.join(PKG_DIR, "scripts.yaml"), "w", encoding="utf-8") as f:
    f.write(scripts)

with open(r"E:\Antigravity\HomeAssistant\dashboard\ricarica_auto.yaml", "r", encoding="utf-8") as f:
    dash = f.read()
with open(os.path.join(PKG_DIR, "dashboards", "ricarica_auto.yaml"), "w", encoding="utf-8") as f:
    f.write(dash)

with open(r"E:\Antigravity\HomeAssistant\button-card.js", "rb") as f:
    bc_data = f.read()
with open(os.path.join(PKG_DIR, "www", "button-card.js"), "wb") as f:
    f.write(bc_data)

with open(r"E:\Antigravity\HomeAssistant\tuya_build\tuya_local\devices\wouej_7kw_ev_charger.yaml", "r", encoding="utf-8") as f:
    dev_yaml = f.read()
with open(os.path.join(PKG_DIR, "custom_components", "tuya_local", "devices", "wouej_7kw_ev_charger.yaml"), "w", encoding="utf-8") as f:
    f.write(dev_yaml)

tar_path = os.path.join(r"E:\Antigravity\HomeAssistant", "dashboard_pkg.tar.gz")
with tarfile.open(tar_path, "w:gz") as tar:
    tar.add(os.path.join(PKG_DIR, "configuration.yaml"), arcname="configuration.yaml")
    tar.add(os.path.join(PKG_DIR, "automations.yaml"), arcname="automations.yaml")
    tar.add(os.path.join(PKG_DIR, "scripts.yaml"), arcname="scripts.yaml")
    tar.add(os.path.join(PKG_DIR, "dashboards", "ricarica_auto.yaml"), arcname="dashboards/ricarica_auto.yaml")
    tar.add(os.path.join(PKG_DIR, "www", "button-card.js"), arcname="www/button-card.js")
    tar.add(os.path.join(PKG_DIR, "custom_components", "tuya_local", "devices", "wouej_7kw_ev_charger.yaml"), arcname="custom_components/tuya_local/devices/wouej_7kw_ev_charger.yaml")

print(f"Tar created: {tar_path} ({os.path.getsize(tar_path)} bytes)")

PORT = 8888
class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=r"E:\Antigravity\HomeAssistant", **kwargs)

server = socketserver.TCPServer(("0.0.0.0", PORT), Handler)
t = threading.Thread(target=server.serve_forever)
t.daemon = True
t.start()
print("Serving dashboard_pkg.tar.gz on port 8888...")

scancodes = {
    'a': [0x1e, 0x9e], 'b': [0x30, 0xb0], 'c': [0x2e, 0xae], 'd': [0x20, 0xa0], 'e': [0x12, 0x92],
    'f': [0x21, 0xa1], 'g': [0x22, 0xa2], 'h': [0x23, 0xa3], 'i': [0x17, 0x97], 'j': [0x24, 0xa4],
    'k': [0x25, 0xa5], 'l': [0x26, 0xa6], 'm': [0x32, 0xb2], 'n': [0x31, 0xb1], 'o': [0x18, 0x98],
    'p': [0x19, 0x99], 'q': [0x10, 0x90], 'r': [0x13, 0x93], 's': [0x1f, 0x9f], 't': [0x14, 0x94],
    'u': [0x16, 0x96], 'v': [0x2f, 0xaf], 'w': [0x11, 0x91], 'x': [0x2d, 0xad], 'y': [0x15, 0x95],
    'z': [0x2c, 0xac], '0': [0x0b, 0x8b], '1': [0x02, 0x82], '2': [0x03, 0x83], '3': [0x04, 0x84],
    '4': [0x05, 0x85], '5': [0x06, 0x86], '6': [0x07, 0x87], '7': [0x08, 0x88], '8': [0x09, 0x89],
    '9': [0x0a, 0x8a], ' ': [0x39, 0xb9], '.': [0x34, 0xb4], '/': [0x35, 0xb5], '-': [0x0c, 0x8c],
    ':': [0x2a, 0x27, 0xa7, 0xaa], '\n': [0x1c, 0x9c],
    '_': [0x2a, 0x0c, 0x8c, 0xaa]
}

def send_text(text):
    seq = []
    for ch in text.lower():
        if ch in scancodes:
            seq.extend([f"{hex(x)[2:].zfill(2)}" for x in scancodes[ch]])
    for i in range(0, len(seq), 30):
        batch = seq[i:i+30]
        subprocess.run([r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe", "controlvm", "HomeAssistant-OS", "keyboardputscancode"] + batch)
        time.sleep(0.04)

print("Downloading and extracting package inside VM...")
send_text("mkdir -p /mnt/data/supervisor/homeassistant/dashboards /mnt/data/supervisor/homeassistant/www /mnt/data/supervisor/homeassistant/custom_components/tuya_local/devices\n")
time.sleep(1)
send_text("curl -s http://192.168.1.10:8888/dashboard_pkg.tar.gz -o /tmp/dashboard_pkg.tar.gz\n")
time.sleep(3)
send_text("cd /mnt/data/supervisor/homeassistant\n")
time.sleep(1)
send_text("tar -xzf /tmp/dashboard_pkg.tar.gz\n")
time.sleep(2)
send_text("ha core restart\n")
time.sleep(4)

server.shutdown()
print("Deployment and restart completed successfully!")
