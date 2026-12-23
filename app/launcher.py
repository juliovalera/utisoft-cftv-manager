"""Confere se a porta local pertence ao Utisoft antes de abrir o navegador."""
import http.client

from .config import HOST, PORT

URL = f"http://{HOST}:{PORT}/"


def ready():
    client = http.client.HTTPConnection(HOST, PORT, timeout=4)
    try:
        client.request("GET", "/api/saude")
        response = client.getresponse()
        if response.status != 200 or response.read(100) != b"utisoft-cftv-manager":
            raise RuntimeError("A porta 8787 está ocupada. Encerre a versão anterior ou o outro programa.")
        return True
    except ConnectionRefusedError:
        return False
    except (OSError, http.client.HTTPException):
        raise RuntimeError("O servidor na porta 8787 não respondeu. Tente novamente.") from None
    finally:
        client.close()
