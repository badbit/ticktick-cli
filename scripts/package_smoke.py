"""Verifica importación y recursos del wheel instalado fuera del checkout."""
import asyncio
from pathlib import Path

import ticktick_tui
from ticktick_tui.app import TickTickApp
from ticktick_tui.service import Service
from ticktick_tui.storage import Store


async def main():
    module = Path(ticktick_tui.__file__).resolve()
    assert "/tmp/ticktick-wheel-check." in str(module), module
    assert module.with_name("app.tcss").is_file()
    store = Store()
    try:
        app = TickTickApp(Service(None, store, demo=True))
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            assert app.tasks
            assert not app.query_one("#details-panel").display
        print("WHEEL PASS: importación fuera del checkout, CSS incluido e interfaz operativa.")
    finally:
        store.close()


if __name__ == "__main__":
    asyncio.run(main())
