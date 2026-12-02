"""Start the packaged local web client and its Python API."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

import uvicorn


def bundle_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def frontend_root() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "web" / "dist"
    return bundle_root() / "web" / "dist"


def load_models(path: Path) -> list[dict[str, str]]:
    models = json.loads(path.read_text(encoding="utf-8"))["models"]
    if not models or any(not all(key in model for key in ("id", "title", "file"))
                         for model in models):
        raise ValueError("model manifest must contain id, title and file for each model")
    if len({model["id"] for model in models}) != len(models):
        raise ValueError("duplicate model id")
    return models


def main(*, lobby: bool = False) -> None:
    parser = argparse.ArgumentParser(description="Host a Through the Ages game")
    parser.add_argument("--model", help="model id from models/manifest.json")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0" if lobby else "127.0.0.1",
                        help="bind address; use a LAN address only with trusted players")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    root = bundle_root()
    frontend = frontend_root()
    models = [] if lobby else load_models(root / "models" / "manifest.json")
    if args.list_models:
        for model in models:
            print(f"{model['id']}: {model['title']}")
        return
    if not lobby:
        import torch
        chosen = next((m for m in models if m["id"] == (args.model or models[0]["id"])), None)
        if chosen is None:
            parser.error("unknown model; run --list-models")
        checkpoint = (root / "models" / chosen["file"]).resolve()
        if not checkpoint.is_file():
            parser.error(f"model file not found: {checkpoint}")
        os.environ["TTA_WEB_AI_CHECKPOINT"] = str(checkpoint)
        os.environ["TTA_WEB_AI_DEVICE"] = "cpu"
        torch.set_num_threads(1)
        print(f"Model: {chosen['title']}", flush=True)
    if not frontend.joinpath("index.html").is_file():
        parser.error(f"built web client not found: {frontend}")
    if args.port < 1 or args.port > 65535:
        parser.error("port must be between 1 and 65535")

    with socket.socket() as probe:
        try:
            probe.bind((args.host, args.port))
        except OSError as exc:
            parser.error(f"cannot use {args.host}:{args.port}: {exc}")

    os.environ["TTA_FRONTEND_DIST"] = str(frontend)
    os.environ["TTA_DB_PATH"] = str(root / "data" / "tta.sqlite3")
    local_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    local_url = f"http://{local_host}:{args.port}/" + ("" if lobby else "?local=1")
    if lobby:
        if args.host == "0.0.0.0":
            try:
                addresses = sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
                                    if not a[4][0].startswith("127.")})
            except OSError:
                addresses = []
        else:
            addresses = [args.host] if local_host != "127.0.0.1" else []
        for address in addresses:
            print(f"Friends on this network: http://{address}:{args.port}/", flush=True)
    if not args.no_browser:
        def open_when_ready() -> None:
            for _ in range(60):
                try:
                    with socket.create_connection((local_host, args.port), timeout=.2):
                        webbrowser.open(local_url)
                        return
                except OSError:
                    time.sleep(.25)

        threading.Thread(target=open_when_ready, daemon=True).start()
    print(f"Open {local_url} (Ctrl+C to stop)", flush=True)
    uvicorn.run("tta.server.app:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
