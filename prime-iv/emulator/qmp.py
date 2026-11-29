"""Send one QMP command to a run started with QMP=SOCKET prime-iv/emulator/run.sh ...

    python3 prime-iv/emulator/qmp.py SOCKET screendump '{"filename": "/abs/lcd.png", "format": "png"}'

Prints the reply. ponytail: one command per connection, events are skipped.
"""
import json
import socket
import sys

s = socket.socket(socket.AF_UNIX)
s.connect(sys.argv[1])
f = s.makefile('rw')


def cmd(c, a=None):
    f.write(json.dumps({'execute': c, **({'arguments': a} if a else {})}) + '\n')
    f.flush()
    while True:
        r = json.loads(f.readline())
        if 'return' in r or 'error' in r:
            return r


f.readline()                                    # greeting
cmd('qmp_capabilities')
r = cmd(sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else None)
print(json.dumps(r))
sys.exit('error' in r)
