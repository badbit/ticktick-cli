"""Exporta pantallas ficticias para revisión visual; no consulta credenciales."""
import asyncio
import os
from pathlib import Path

from ticktick_tui.app import TickTickApp
from ticktick_tui.service import Service
from ticktick_tui.storage import Store


async def main():
    # Preview the color layout even when the agent's shell has NO_COLOR set.
    os.environ.pop("NO_COLOR", None)
    output = Path("artifacts")
    output.mkdir(exist_ok=True)
    store = Store()
    app = TickTickApp(Service(None, store, demo=True))
    try:
        async with app.run_test(size=(140, 38)) as pilot:
            await pilot.pause()
            app.save_screenshot("pantalla-completa.svg", path=str(output))
            await pilot.press("e")
            await pilot.pause()
            app.save_screenshot("editor.svg", path=str(output))
            await pilot.press("escape")
            await pilot.resize_terminal(80, 24)
            await pilot.pause()
            app.save_screenshot("terminal-80.svg", path=str(output))
    finally:
        store.close()
    try:
        import cairosvg
    except ImportError:
        print("SVG exportados en artifacts/. CairoSVG es opcional para convertirlos a PNG.")
    else:
        for filename in output.glob("*.svg"):
            svg = filename.read_text().replace("font-family: Fira Code, monospace;", "font-family: DejaVu Sans Mono;")
            cairosvg.svg2png(bytestring=svg.encode(), write_to=str(filename.with_suffix(".png")))
        print("SVG y PNG exportados en artifacts/.")


if __name__ == "__main__":
    asyncio.run(main())
