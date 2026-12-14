
import pytest
from textual.widgets import Button, DataTable, Input, TextArea

from ticktick_tui.api import APIError
from ticktick_tui.app import ConfirmScreen, InfoScreen, TaskEditor, TickTickApp
from ticktick_tui.service import Service
from ticktick_tui.storage import Store


@pytest.fixture
def service():
    store = Store()
    value = Service(None, store, demo=True)
    yield value
    store.close()


async def test_fullscreen_navigation_search_resize(service):
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(140, 38)) as pilot:
        await pilot.pause()
        assert app.query_one("#tasks", DataTable).row_count == 5
        assert app.query_one("#details-panel").display
        await pilot.press("down")
        selected = app.selected_id
        app.action_refresh()
        await pilot.pause()
        assert app.selected_id == selected
        await pilot.press("slash", "l", "e", "e", "r")
        assert app.query_one("#search", Input).value == "leer"
        assert app.query_one("#tasks", DataTable).row_count == 1
        await pilot.press("escape", "enter")
        assert isinstance(app.screen, InfoScreen)
        await pilot.press("escape")
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        assert not app.query_one("#details-panel").display
        await pilot.resize_terminal(55, 20)
        await pilot.pause()
        assert not app.query_one("#nav-panel").display
        await pilot.press("l")
        assert app.query_one("#nav-panel").display
        await pilot.press("home", "enter")
        assert app.view == "today"
        assert app.query_one("#tasks-panel").display


@pytest.mark.parametrize("width", [55, 80, 100, 140])
async def test_initial_size_and_columns(service, width):
    app = TickTickApp(service)
    async with app.run_test(size=(width, 24)) as pilot:
        await pilot.pause()
        assert app.query_one("#details-panel").display == (width >= 112)
        assert app.query_one("#nav-panel").display == (width >= 64)
        assert len(app.query_one("#tasks", DataTable).columns) == (4 if width >= 120 else 3)


async def test_project_column_appears_and_disappears_on_resize(service):
    # Regression: on Windows the initial layout emitted no resize event, so
    # the column choice made before first layout stuck at 3 columns at 140.
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        table = app.query_one("#tasks", DataTable)
        assert len(table.columns) == 3
        await pilot.resize_terminal(140, 24)
        await pilot.pause()
        assert len(table.columns) == 4
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        assert len(table.columns) == 3


@pytest.mark.parametrize("width", [55, 64, 80, 100, 112, 119, 120, 140])
async def test_loaded_tasks_fit_without_horizontal_scrolling(service, width):
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(width, 24)) as pilot:
        await pilot.pause()
        task = service.snapshot["tasks"][0]
        service.snapshot["tasks"] = [dict(task, id=f"loaded-{i}") for i in range(80)]
        app.render_snapshot()
        await pilot.pause()
        table = app.query_one("#tasks", DataTable)
        assert table.row_count == 80
        assert table.show_vertical_scrollbar
        assert table.virtual_size.width <= table.scrollable_content_region.width
        assert not table.show_horizontal_scrollbar
        await pilot.press("end")
        selected = app.selected_id
        scroll = table.scroll_y
        app.action_refresh()
        await pilot.pause()
        assert app.selected_id == selected
        assert table.scroll_y == scroll


@pytest.mark.parametrize("initial_height", [12, 24])
async def test_short_terminal_keeps_tasks_search_and_navigation_usable(service, initial_height):
    task = service.snapshot["tasks"][0]
    service.snapshot["tasks"] = [dict(task, id=f"loaded-{i}") for i in range(80)]
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(80, initial_height)) as pilot:
        await pilot.pause()
        table = app.query_one("#tasks", DataTable)
        await pilot.press("down")
        selected = app.selected_id
        for width, height in [(80, 12), (55, 12), (140, 12), (80, 24)]:
            await pilot.resize_terminal(width, height)
            await pilot.pause()
            assert app.selected_id == selected
            assert table.scrollable_content_region.height >= table.header_height + 3
            assert not table.show_horizontal_scrollbar
            assert table.region.bottom <= app.query_one("#sync-status").region.y
        await pilot.resize_terminal(55, 12)
        await pilot.press("slash", *"no existe")
        assert table.row_count == 0
        await pilot.press("escape")
        assert table.row_count == 80
        await pilot.press("l")
        assert app.query_one("#nav-panel").display
        await pilot.press("home", "enter")
        await pilot.pause()
        assert app.query_one("#tasks-panel").display
        assert table.scrollable_content_region.height >= table.header_height + 3
        assert not table.show_horizontal_scrollbar


async def test_create_edit_complete_through_keyboard(service):
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(140, 46)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, TaskEditor)
        await pilot.press(*"Prueba nueva")
        app.screen.query_one("#task-content", TextArea).text = "Notas que deben conservarse"
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert not isinstance(app.screen, TaskEditor)
        created = next(t for t in service.snapshot["tasks"] if t["title"] == "Prueba nueva")
        table = app.query_one("#tasks", DataTable)
        table.move_cursor(row=next(i for i, t in enumerate(app.tasks) if t["id"] == created["id"]))
        await pilot.pause()
        await pilot.press("e")
        assert isinstance(app.screen, TaskEditor)
        title = app.screen.query_one("#task-title", Input)
        title.value = "Título cambiado"
        app.action_refresh()  # Background refresh while a modal is open must be safe.
        await pilot.pause()
        assert "Demostración" in app._message
        assert title.value == "Título cambiado"
        await pilot.press("ctrl+s")
        await pilot.pause()
        updated = next(t for t in service.snapshot["tasks"] if t["id"] == created["id"])
        assert updated["title"] == "Título cambiado"
        assert updated["content"] == "Notas que deben conservarse"
        await pilot.press("x")
        assert isinstance(app.screen, ConfirmScreen)
        await pilot.click("#confirm")
        await pilot.pause()
        assert next(t for t in service.snapshot["tasks"] if t["id"] == created["id"])["status"] == 2


async def test_editor_preserves_untouched_fields(service):
    task = service.snapshot["tasks"][0]
    task.update(repeatFlag="RRULE:FREQ=DAILY", reminders=["TRIGGER:PT0S"],
                items=[{"id": "sub", "title": "Subtarea", "status": 0}],
                parentId="parent", tags=[])
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(130, 44)) as pilot:
        await pilot.pause()
        editor = TaskEditor(service, app.tz, task=task)
        app.push_screen(editor)
        await pilot.pause()
        editor.query_one("#task-title", Input).value = "Solo cambia título"
        assert editor.collect() == {"title": "Solo cambia título"}
        await pilot.press("escape")


async def test_editor_clearing_date_also_clears_is_all_day(service):
    task = service.snapshot["tasks"][0]
    task.update(isAllDay=True, dueDate="2026-09-12T00:00:00+0000", timeZone="UTC")
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(130, 44)) as pilot:
        await pilot.pause()
        editor = TaskEditor(service, app.tz, task=dict(task))
        app.push_screen(editor)
        await pilot.pause()
        editor.query_one("#task-due", Input).value = ""
        assert editor.collect() == {"dueDate": "1970-01-01T00:00:00.000+0000", "isAllDay": False}
        await pilot.press("escape")


async def test_editor_date_only_on_timed_task_keeps_original_time(service):
    task = service.snapshot["tasks"][0]
    task.update(isAllDay=False, dueDate="2026-09-12T12:30:00+0000", timeZone="UTC")
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(130, 44)) as pilot:
        await pilot.pause()
        editor = TaskEditor(service, app.tz, task=dict(task))
        app.push_screen(editor)
        await pilot.pause()
        assert editor.original_due.endswith(" 12:30")
        editor.query_one("#task-due", Input).value = "2026-09-20"
        changes = editor.collect()
        assert changes["dueDate"].startswith("2026-09-20T12:30:00")
        assert changes.get("isAllDay", False) is False
        await pilot.press("escape")


async def test_uncertain_save_keeps_editor_and_blocks_second_write(service, monkeypatch):
    calls = []

    async def fail(*args):
        calls.append(args)
        raise APIError("Resultado incierto: comprueba TickTick.", uncertain=True)

    monkeypatch.setattr(service, "mutate", fail)
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(130, 44)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()  # let the editor mount/focus before typing (slow Windows runners)
        await pilot.press(*"Un intento", "ctrl+s")
        await pilot.pause()
        assert isinstance(app.screen, TaskEditor)
        assert app.screen.query_one("#task-title", Input).value == "Un intento"
        assert app.screen.query_one("#save", Button).disabled
        await pilot.press("ctrl+s")
        assert len(calls) == 1
        await pilot.press("escape")


async def test_read_only_project_blocks_editing_too(service):
    for project in service.snapshot["projects"]:
        project["permission"] = "read"
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(140, 40)) as pilot:
        await pilot.pause()
        await pilot.press("e")
        assert not isinstance(app.screen, TaskEditor)


async def test_editor_unblocks_after_refresh_confirms_state(service, monkeypatch):
    calls = []

    async def fail(*args):
        raise APIError("Resultado incierto.", uncertain=True)

    async def ok(*args):
        calls.append(args)

    monkeypatch.setattr(service, "mutate", fail)
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(130, 44)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()  # let the editor mount/focus before typing (slow Windows runners)
        await pilot.press(*"Un intento", "ctrl+s")
        await pilot.pause()
        assert isinstance(app.screen, TaskEditor)
        assert app.screen.blocked
        # A later successful refresh confirms server state (new synced_at).
        service.snapshot["synced_at"] = "2999-01-01T00:00:00+00:00"
        monkeypatch.setattr(service, "mutate", ok)
        await pilot.press("ctrl+s")
        await pilot.pause()
        assert len(calls) == 1
        assert not isinstance(app.screen, TaskEditor)


async def test_markup_in_task_is_plain_text_and_read_only_guard(service):
    task = service.snapshot["tasks"][0]
    task["title"] = "[red]Literal[/red]"
    task["content"] = "[link=https://example.com]texto[/link]"
    for project in service.snapshot["projects"]:
        project["permission"] = "read"
    app = TickTickApp(service, view="all")
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause()
        await pilot.press("n")
        assert not isinstance(app.screen, TaskEditor)
        assert any("[red]Literal[/red]" == str(app.query_one("#tasks", DataTable).get_row(t["id"])[1])
                   for t in app.tasks if t["id"] == task["id"])
