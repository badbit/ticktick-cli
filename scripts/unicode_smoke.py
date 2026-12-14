"""Comprueba iconos y bordes con datos ficticios en un tmux aislado."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ticktick_tui.terminal import plain_icons

DEMO = """
from ticktick_tui.app import TickTickApp
from ticktick_tui.service import Service
from ticktick_tui.storage import Store

store = Store()
service = Service(None, store, demo=True)
service.snapshot['projects'][0]['name'] = '👨‍🏫Clases y tutorías con nombre largo'
service.snapshot['projects'][1]['name'] = '🏛️Cultura y gestión'
task = service.snapshot['tasks'][0]
service.snapshot['tasks'] = [dict(task, id=f'emoji-{i:03}',
    title=f'Tarea {i:03} 👨‍🔬 Investigación', content='✉️ Recordar envío',
    tags=['🏛️Cultura']) for i in range(80)]
try:
    TickTickApp(service, view='all').run()
finally:
    store.close()
"""


def main():
    tmux = shutil.which("tmux")
    if not tmux:
        print("tmux no está instalado; prueba omitida.")
        return 1
    with tempfile.TemporaryDirectory(prefix="ticktick-unicode-smoke-") as directory:
        command = [tmux, "-f", os.devnull, "-S", str(Path(directory) / "tmux.sock")]

        def run(*args):
            return subprocess.run([*command, *args], check=True, capture_output=True, text=True).stdout

        try:
            run("new-session", "-d", "-s", "unicode", "-x", "160", "-y", "32",
                sys.executable, "-c", DEMO)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                pane = run("capture-pane", "-p", "-t", "unicode")
                if "80 tareas" in pane and "Investigación" in pane:
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("No apareció la pantalla con los ejemplos Unicode.")
            assert plain_icons(pane) == pane, "Se enviaron emojis sin filtrar a tmux."
            lines = pane.splitlines()
            for row in range(2, 27):
                assert lines[row][99] == "│", f"Borde de detalles desplazado en fila {row}."
                assert lines[row][133] == "│", f"Borde de navegación desplazado en fila {row}."
            assert "*" in pane, "Faltan los marcadores de compatibilidad."
            run("send-keys", "-t", "unicode", "q")
            print("UNICODE PASS: 80 tareas con emojis; bordes alineados y marcadores automáticos en tmux.")
            return 0
        finally:
            subprocess.run([*command, "kill-server"], check=False, capture_output=True)


if __name__ == "__main__":
    raise SystemExit(main())
