import subprocess
import time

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

cmds = [
    "curl -sL https://github.com/make-all/tuya-local/archive/refs/tags/2026.11.1.tar.gz -o /tmp/tuya.tar.gz\n",
    "tar -xzf /tmp/tuya.tar.gz -C /tmp\n",
    "mkdir -p /mnt/data/supervisor/homeassistant/custom_components\n",
    "cp -r /tmp/tuya-local-2026.11.1/custom_components/tuya_local /mnt/data/supervisor/homeassistant/custom_components/\n",
    "ls -la /mnt/data/supervisor/homeassistant/custom_components/tuya_local/manifest.json\n"
]

for cmd in cmds:
    print("Sending:", cmd.strip())
    send_text(cmd)
    if "curl" in cmd:
        time.sleep(8)
    else:
        time.sleep(2)

time.sleep(2)
subprocess.run([r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe", "controlvm", "HomeAssistant-OS", "screenshotpng", r"E:\Antigravity\HomeAssistant\vm\screen_tuyalocal3.png"])
print("Done!")
