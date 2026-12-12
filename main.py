"""Entry point: starts the server and opens the UI in the browser."""
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from config import HOST, OPEN_BROWSER, PORT

# 0.0.0.0 means "all interfaces" and is not an address a browser can open.
LOCAL_HOST = "127.0.0.1" if HOST == "0.0.0.0" else HOST
URL = f"http://{LOCAL_HOST}:{PORT}"


def is_listening() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((LOCAL_HOST, PORT)) == 0


def open_browser_when_ready() -> None:
    for _ in range(60):
        if is_listening():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


def main() -> None:
    if is_listening():
        sys.exit(f"Port {PORT} is already in use. The app may already be running: {URL}\n"
                 "Stop it, or set RAG_PORT to another port.")
    from server import app

    print(f"\nRAG Assistant: {URL}\nKeep this window open; press Ctrl+C to stop.\n", flush=True)
    if OPEN_BROWSER:
        threading.Thread(target=open_browser_when_ready, daemon=True).start()
    try:
        uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
    except KeyboardInterrupt:  # Ctrl+C is the normal way to stop the app
        print("Server stopped.")


if __name__ == "__main__":
    main()
