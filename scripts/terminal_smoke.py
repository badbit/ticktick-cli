"""Prueba aislada de la demostración en tmux. No toca sesiones existentes."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def main():
    tmux = shutil.which("tmux")
    if not tmux:
        print("tmux no está instalado; prueba omitida.")
        return 1
    with tempfile.TemporaryDirectory(prefix="ticktick-terminal-smoke-") as directory:
        command = [tmux, "-f", os.devnull, "-S", str(Path(directory) / "tmux.sock")]

        def run(*args, check=True):
            return subprocess.run([*command, *args], check=check, capture_output=True, text=True)

        def wait_for(text, present=True):
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                pane = run("capture-pane", "-p", "-t", "demo", check=False).stdout
                if (text in pane) == present:
                    return
                time.sleep(0.1)
            raise RuntimeError(f"No apareció la pantalla esperada: {text}")

        try:
            run("new-session", "-d", "-s", "demo", "-x", "120", "-y", "32",
                sys.executable, "-m", "ticktick_tui", "--demo")
            wait_for("Hoy y vencidas")
            run("send-keys", "-t", "demo", "n")
            wait_for("Nueva tarea")
            run("send-keys", "-t", "demo", "Escape")
            wait_for("Nueva tarea", present=False)
            wait_for("Hoy y vencidas")
            run("send-keys", "-t", "demo", "q")
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if run("has-session", "-t", "demo", check=False).returncode != 0:
                    print("TMUX PASS: pantalla completa, formulario, cierre y salida limpia.")
                    return 0
                time.sleep(0.1)
            raise RuntimeError("La demostración no terminó al pulsar q.")
        finally:
            # The socket is private to this test, never the user's Byobu/tmux server.
            run("kill-server", check=False)


if __name__ == "__main__":
    raise SystemExit(main())
