"""Run the local API only while its PowerShell launcher is alive."""

import argparse
import ctypes
import os
from pathlib import Path
import sys
import threading

import uvicorn


def watch_parent(parent_pid: int) -> None:
    """Terminate the API if PyCharm closes the launcher's terminal abruptly."""
    if os.name != "nt":
        raise RuntimeError("the local PowerShell launcher requires Windows")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.WaitForSingleObject.restype = ctypes.c_ulong
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int

    synchronize = 0x00100000
    infinite = 0xFFFFFFFF
    handle = kernel32.OpenProcess(synchronize, False, parent_pid)
    if not handle:
        raise OSError(ctypes.get_last_error(), "cannot watch launcher process")

    def wait_for_parent() -> None:
        try:
            kernel32.WaitForSingleObject(handle, infinite)
            os._exit(0)
        finally:
            kernel32.CloseHandle(handle)

    threading.Thread(target=wait_for_parent, daemon=True).start()


def watch_launcher_pipe() -> None:
    """A closed parent-owned pipe also stops the API on normal script exit."""
    def wait_for_eof() -> None:
        try:
            os.read(sys.stdin.fileno(), 1)
        finally:
            os._exit(0)

    threading.Thread(target=wait_for_eof, daemon=True).start()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--parent-pid", type=int, required=True)
    args = parser.parse_args()
    try:
        import torch
    except ImportError:
        pass
    watch_parent(args.parent_pid)
    watch_launcher_pipe()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    uvicorn.run("tta.server.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
