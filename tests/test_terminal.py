from copy import deepcopy

import pytest
from rich.cells import cell_len
from rich.segment import ControlType, Segment
from rich.style import Style
from textual.color import Color
from textual.widgets import Input

from ticktick_tui.__main__ import parser
from ticktick_tui.app import TaskEditor, TickTickApp
from ticktick_tui.service import Service
from ticktick_tui.storage import Store
from ticktick_tui.terminal import PlainIconsFilter, plain_icons


@pytest.mark.parametrize("text", [
    "👨‍🏫Clases y tutorías", "👨‍🔬Investigación", "🏛️Cultura", "✉️Lecturas",
    "📝Revista", "👍🏽Tarea", "🇲🇽Viaje", "1️⃣ Paso", "©️ Nota", "Familia 👨‍👩‍👧‍👦",
])
def test_plain_icons_preserves_rendered_width(text):
    result = plain_icons(text)
    assert result != text
    assert cell_len(result) == cell_len(text)
    assert "\u200d" not in result and "\ufe0f" not in result
    assert all(ord(character) < 0x1F000 for character in result)


def test_filter_preserves_accents_borders_styles_and_control_sequences():
    label = "│ Acción • Información — 日本語 e\u0301 │"
    assert plain_icons(label) == label
    style = Style(color="cyan", bgcolor="blue", bold=True)
    control = Segment("\x1b[0m", control=[(ControlType.CARRIAGE_RETURN,)])
    segments = [Segment("👨‍🏫Docencia", style), control]
    rendered = PlainIconsFilter().apply(segments, Color(0, 0, 0))
    assert rendered[0].style == style
    assert rendered[0].cell_length == segments[0].cell_length
    assert rendered[1] is control


@pytest.mark.parametrize("environment,mode,enabled", [
    ({}, "auto", False), ({"TMUX": "test"}, "auto", True),
    ({"STY": "test"}, "auto", True), ({}, "plain", True),
    ({"TMUX": "test"}, "unicode", False),
])
def test_icon_mode(environment, mode, enabled, monkeypatch):
    for name in ("TMUX", "STY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    args = parser().parse_args(["--icons", mode, "--demo"])
    store = Store()
    try:
        app = TickTickApp(Service(None, store, demo=True), icons=args.icons)
        assert any(isinstance(f, PlainIconsFilter) for f in app.get_line_filters()) == enabled
    finally:
        store.close()


async def test_plain_icons_does_not_change_editor_or_stored_values():
    store = Store()
    try:
        service = Service(None, store, demo=True)
        task = service.snapshot["tasks"][0]
        task.update(title="👨‍🏫 Preparar clase", content="✉️ Recordar envío", tags=["🏛️Cultura"])
        service.snapshot["projects"][0]["name"] = "👨‍🏫Clases y tutorías"
        original = deepcopy(service.snapshot)
        app = TickTickApp(service, icons="plain", view="all")
        async with app.run_test(size=(140, 38)) as pilot:
            await pilot.pause()
            editor = TaskEditor(service, app.tz, task=task)
            app.push_screen(editor)
            await pilot.pause()
            assert editor.query_one("#task-title", Input).value == task["title"]
            assert editor.collect() == {}
            assert service.snapshot["tasks"] == original["tasks"]
            assert service.snapshot["projects"] == original["projects"]
    finally:
        store.close()
