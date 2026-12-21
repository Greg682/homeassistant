import urllib.request, json

with open('token.txt') as f:
    tok = f.read().strip()

req = urllib.request.Request('http://192.168.1.45/api/states', headers={'Authorization': f'Bearer {tok}'})
with urllib.request.urlopen(req) as resp:
    states = json.loads(resp.read().decode('utf-8'))
    for s in states:
        if any(k in s['entity_id'] for k in ['wouej', 'pulsante', 'cavo', 'ricarica']):
            print(f"{s['entity_id']} = {s['state']}")
