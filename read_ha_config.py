import http.server
import socketserver
import threading
import subprocess
import time

PORT = 8889
content = []

class CustomHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length)
        content.append(body.decode('utf-8', errors='ignore'))
        self.send_response(200)
        self.end_headers()

server = socketserver.TCPServer(("0.0.0.0", PORT), CustomHandler)
t = threading.Thread(target=server.serve_forever)
t.daemon = True
t.start()

scancodes = {
    'c': [0x2e, 0xae], 'u': [0x16, 0x96], 'r': [0x13, 0x93], 'l': [0x26, 0xa6], ' ': [0x39, 0xb9],
    '-': [0x0c, 0x8c], 's': [0x1f, 0x9f], 'd': [0x20, 0xa0], '@': [0x2a, 0x03, 0x83, 0xaa],
    '/': [0x35, 0xb5], 'm': [0x32, 0xb2], 'n': [0x31, 0xb1], 't': [0x14, 0x94], 'a': [0x1e, 0x9e],
    'p': [0x19, 0x99], 'e': [0x12, 0x92], 'r': [0x13, 0x93], 'v': [0x2f, 0xaf], 'i': [0x17, 0x97],
    'o': [0x18, 0x98], 'h': [0x23, 0xa3], '.': [0x34, 0xb4], 'y': [0x15, 0x95], '1': [0x02, 0x82],
    '9': [0x0a, 0x8a], '2': [0x03, 0x83], '6': [0x07, 0x87], '8': [0x09, 0x89], ':': [0x2a, 0x27, 0xa7, 0xaa],
    '\n': [0x1c, 0x9c], 'f': [0x21, 0xa1], 'g': [0x22, 0xa2]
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

cmd = "curl -s -d @/mnt/data/supervisor/homeassistant/configuration.yaml http://192.168.1.10:8889\n"
send_text(cmd)
time.sleep(3)
server.shutdown()

if content:
    print("configuration.yaml content:")
    print(content[0])
    with open(r"E:\Antigravity\HomeAssistant\vm\configuration.yaml", "w") as f:
        f.write(content[0])
else:
    print("No content received.")
