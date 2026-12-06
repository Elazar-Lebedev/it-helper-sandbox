"""Print the first free TCP port from 8000 up (used by the launchers, so an old copy that is
still running on 8000 is never mistaken for the new one)."""
import socket

for port in range(8000, 8100):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        continue
    finally:
        s.close()
    print(port)
    break
else:
    print(8000)
