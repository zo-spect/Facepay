"""Entry point to launch the FacePay web application."""

import os
import socket
from app.config import HOST, PORT
from app.server import create_server


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main() -> None:
    host = os.environ.get("FACEPAY_HOST", HOST)
    port = int(os.environ.get("FACEPAY_PORT", str(PORT)))
    server = create_server(host=host, port=port)
    if not os.environ.get("FACEPAY_HOST_PASSWORD"):
        print("Notice: Using default dev host password. Set FACEPAY_HOST_PASSWORD & FACEPAY_VOICE_API_KEY env vars for production.")
    print(f"FacePay Activation Gateway (new address): http://127.0.0.1:{port}/activate")
    if host == "0.0.0.0":
        print(f"FacePay LAN URL (same Wi-Fi):             http://{_get_lan_ip()}:{port}/activate")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down FacePay server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
