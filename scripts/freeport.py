"""Print the first free TCP port from 8000 up (used by the launchers, so an old copy that is
still running on 8000 is never mistaken for the new one). A port counts as busy if something
answers on it or it cannot be bound."""
import socket


def busy(port: int) -> bool:
    c = socket.socket()
    c.settimeout(0.3)
    try:
        if c.connect_ex(("127.0.0.1", port)) == 0:
            return True
    except OSError:
        pass
    finally:
        c.close()
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


for p in range(8000, 8100):
    if not busy(p):
        print(p)
        break
else:
    print(8000)
