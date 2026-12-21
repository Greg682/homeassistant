import http.server
import socketserver
import threading
import subprocess
import time
import json

PORT = 8889
received = []

class CustomHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length)
        received.append(body)
        self.send_response(200)
        self.end_headers()

server = socketserver.TCPServer(("0.0.0.0", PORT), CustomHandler)
t = threading.Thread(target=server.serve_forever)
t.daemon = True
t.start()

scancodes = {
    'a': [0x1e, 0x9e], 'b': [0x30, 0xb0], 'c': [0x2e, 0xae], 'd': [0x20, 0xa0], 'e': [0x12, 0x92],
    'f': [0x21, 0xa1], 'g': [0x22, 0xa2], 'h': [0x23, 0xa3], 'i': [0x17, 0x97], 'j': [0x24, 0xa4],
    'k': [0x25, 0xa5], 'l': [0x26, 0xa6], 'm': [0x32, 0xb2], 'n': [0x31, 0xb1], 'o': [0x18, 0x98],
    'p': [0x19, 0x99], 'q': [0x10, 0x90], 'r': [0x13, 0x93], 's': [0x1f, 0x9f], 't': [0x14, 0x94],
    'u': [0x16, 0x96], 'v': [0x2f, 0xaf], 'w': [0x11, 0x91], 'x': [0x2d, 0xad], 'y': [0x15, 0x95],
    'z': [0x2c, 0xac], '0': [0x0b, 0x8b], '1': [0x02, 0x82], '2': [0x03, 0x83], '3': [0x04, 0x84],
    '4': [0x05, 0x85], '5': [0x06, 0x86], '6': [0x07, 0x87], '7': [0x08, 0x88], '8': [0x09, 0x89],
    '9': [0x0a, 0x8a], ' ': [0x39, 0xb9], '.': [0x34, 0xb4], '/': [0x35, 0xb5], '-': [0x0c, 0x8c],
    ':': [0x2a, 0x27, 0xa7, 0xaa], '\n': [0x1c, 0x9c], '@': [0x2a, 0x03, 0x83, 0xaa],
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

cmd = "curl -s -X POST --data-binary @/mnt/data/supervisor/homeassistant/.storage/core.entity_registry http://192.168.1.10:8889\n"
send_text(cmd)
time.sleep(4)
server.shutdown()

if received:
    data = json.loads(received[0].decode('utf-8'))
    print("Total entities in registry:", len(data['data']['entities']))
    for ent in data['data']['entities']:
        plat = ent.get('platform', '')
        eid = ent.get('entity_id', '')
        if 'tuya' in plat or 'wouej' in eid or 'charger' in eid:
            print(f"Platform: {plat:<15} ID: {eid}")
