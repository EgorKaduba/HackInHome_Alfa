"""Start a fresh local Groq server; never silently reuse an existing instance."""
import json
import socket
import threading
import webbrowser
from urllib.request import ProxyHandler, build_opener
import uvicorn
from backend import llm
from backend.app import app, BUILD, decision_routes

URL = "http://127.0.0.1:8765"
local = build_opener(ProxyHandler({}))


def current_server():
    try:
        with local.open(URL + "/api/config", timeout=1) as response:
            return json.load(response)
    except (OSError, ValueError):
        return {}


def port_busy():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", 8765)) == 0


def main():
    if port_busy():
        print("ERROR: Port 8765 is already occupied. Stop the old server (Ctrl+C).")
        old = current_server()
        if old.get("app") == "ai-process-architect":
            print("Existing AI Process Architect detected. It will NOT be reused.")
        print('PowerShell: Get-NetTCPConnection -LocalPort 8765 -State Listen')
        return 1
    if llm.config() != (llm.GROQ_BASE, llm.GROQ_MODEL):
        print("ERROR: Set LLM_BASE_URL=https://api.groq.com/openai/v1 and")
        print("LLM_MODEL=openai/gpt-oss-20b in .env next to run.cmd.")
        return 2
    features = decision_routes()
    if not all(features.values()):
        print("ERROR: Assistant routes are missing. Extract the entire update into this project folder.")
        return 3
    print("Build:", BUILD)
    print("API routes: /api/assistant/chat, /api/assistant/roadmap — OK")
    print("Provider: Groq | Model: openai/gpt-oss-20b | LLM timeout: 9 s")
    print("API key:", "configured" if llm.configured() else "MISSING (local mode only)")

    def open_when_ready():
        from time import sleep
        for _ in range(50):
            cfg = current_server()
            if cfg.get("build") == BUILD and cfg.get("features") == {"chat": True, "roadmap": True}:
                webbrowser.open(URL)
                return
            sleep(.2)

    threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8765)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
