from __future__ import annotations

import os
from copy import deepcopy
from datetime import datetime

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    OptionList,
    Select,
    Static,
    TextArea,
)
from textual.widgets.option_list import Option

from .api import APIError
from .model import PRIORITIES, VIEWS, due_label, select_tasks, valid_zone, zone
from .terminal import PlainIconsFilter


def details_text(task, project_names, tz):
    if not task:
        return Text("Selecciona una tarea para ver sus detalles.", style="dim")
    text = Text(task.get("title", "Sin título") + "\n\n", style="bold")
    for label, value in [("Lista", project_names.get(task.get("projectId"), "—")),
                         ("Fecha", due_label(task, tz)),
                         ("Prioridad", PRIORITIES.get(task.get("priority", 0), "—")),
                         ("Etiquetas", ", ".join(task.get("tags") or []) or "—")]:
        text.append(f"{label}\n", style="dim")
        text.append(f"{value}\n\n", style="")
    for field, label in [("content", "Notas"), ("desc", "Descripción")]:
        if task.get(field):
            text.append(label + "\n", style="dim")
            text.append(str(task[field]) + "\n\n", style="")
    if task.get("items"):
        text.append("Lista de verificación\n", style="dim")
        for item in task["items"]:
            text.append(f"{'☑' if item.get('status') else '☐'} {item.get('title', '')}\n", style="")
    if task.get("repeatFlag"):
        text.append("\nRepetición\n", style="dim")
        text.append(str(task["repeatFlag"]) + "\n", style="")
    if task.get("reminders"):
        text.append("\nRecordatorios\n", style="dim")
        text.append("\n".join(task["reminders"]), style="")
    return text


class MainScreen(Screen):
    def on_resize(self, event):
        self.set_class(event.size.width < 112, "compact")
        self.set_class(event.size.width < 64, "narrow")
        self.set_class(event.size.height < 18, "short")
        if self.app.is_mounted:
            self.app.call_after_refresh(self.app.render_snapshot)


class TaskTable(DataTable):
    def on_resize(self, event):
        # Panel visibility and padding can change independently of terminal width.
        if self.app.is_mounted:
            self.app.call_after_refresh(self.app.render_snapshot)


class InfoScreen(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Cerrar")]  # noqa: RUF012 - Textual class-level bindings

    def __init__(self, content):
        super().__init__()
        self.content = content

    def compose(self):
        with Vertical(id="info-dialog"):
            with VerticalScroll():
                yield Static(self.content, markup=False)
            yield Button("Cerrar · Esc", id="close")

    @on(Button.Pressed, "#close")
    def close_dialog(self):
        self.dismiss()


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [("escape", "cancel", "Cancelar")]  # noqa: RUF012 - Textual class-level bindings

    def __init__(self, task):
        super().__init__()
        self.task_data = task

    def compose(self):
        with Vertical(id="confirm-dialog"):
            yield Label("Completar tarea", classes="dialog-title")
            yield Static(self.task_data.get("title", ""), markup=False)
            if self.task_data.get("repeatFlag"):
                yield Static("TickTick gestionará la siguiente repetición.")
            with Horizontal(classes="buttons"):
                yield Button("Cancelar", id="cancel")
                yield Button("Completar", id="confirm", variant="success")

    @on(Button.Pressed)
    def choose(self, event):
        self.dismiss(event.button.id == "confirm")

    def action_cancel(self):
        self.dismiss(False)


class TaskEditor(ModalScreen[bool]):
    BINDINGS = [Binding("ctrl+s", "save", "Guardar"), Binding("escape", "cancel", "Cancelar")]  # noqa: RUF012

    def __init__(self, service, tz, *, task=None, project_id=None):
        super().__init__()
        self.service = service
        self.tz = (valid_zone(task.get("timeZone")) or tz) if task and task.get("timeZone") else tz
        self.baseline = deepcopy(task)
        self.project_id = project_id
        self.busy = False
        self.blocked = False
        self._blocked_synced_at = None
        self.original_due = ""
        if task and isinstance(task.get("dueDate"), str) and task.get("dueDate"):
            try:
                dt = datetime.fromisoformat(task["dueDate"])  # 3.11+ parses trailing Z
                dt = dt.astimezone(valid_zone(task.get("timeZone")) or tz)
                self.original_due = dt.strftime("%Y-%m-%d" if task.get("isAllDay") else "%Y-%m-%d %H:%M")
            except (ValueError, TypeError, AttributeError):
                self.original_due = task["dueDate"]

    def compose(self) -> ComposeResult:
        task = self.baseline or {}
        with Vertical(id="editor-dialog"):
            yield Label("Editar tarea" if self.baseline else "Nueva tarea", classes="dialog-title")
            with VerticalScroll(id="editor-fields"):
                yield Label("Título")
                yield Input(task.get("title", ""), id="task-title", max_length=1000)
                if not self.baseline:
                    projects = [(Text(p.get("name", p["id"])), p["id"]) for p in self.service.snapshot["projects"]
                                if p.get("permission", "write") != "read" and p.get("kind") != "NOTE"]
                    yield Label("Lista")
                    yield Select(projects, id="task-project", allow_blank=False,
                                 value=self.project_id if self.project_id in [v for _, v in projects] else Select.NULL)
                yield Label(f"Vencimiento · AAAA-MM-DD [HH:MM] · {self.tz}")
                yield Input(self.original_due, placeholder="Sin fecha", id="task-due")
                yield Label("Prioridad")
                yield Select([(v, k) for k, v in PRIORITIES.items()], id="task-priority",
                             value=task.get("priority") or 0, allow_blank=False)
                yield Label("Etiquetas · separadas por comas")
                yield Input(", ".join(task.get("tags") or []), id="task-tags")
                yield Label("Notas")
                yield TextArea(task.get("content") or "", id="task-content", soft_wrap=True)
            yield Static("", id="editor-error", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("Cancelar · Esc", id="cancel")
                yield Button("Guardar · Ctrl+S", id="save", variant="primary")

    def on_mount(self):
        self.query_one("#task-title", Input).focus()

    def collect(self):
        title = self.query_one("#task-title", Input).value.strip()
        if not title:
            raise ValueError("Escribe un título.")
        task = self.baseline or {}
        fields = {"title": title, "content": self.query_one("#task-content", TextArea).text,
                  "priority": self.query_one("#task-priority", Select).value,
                  "tags": list(dict.fromkeys(t.strip() for t in self.query_one("#task-tags", Input).value.split(",") if t.strip()))}
        if not self.baseline:
            project = self.query_one("#task-project", Select).value
            if project is Select.NULL:
                raise ValueError("Selecciona una lista.")
            fields["projectId"] = project
        due = self.query_one("#task-due", Input).value.strip()
        if due != self.original_due:
            if not due:
                # TickTick sentinel for clearing an existing date (third-party
                # client convention; absent from the official OpenAPI docs).
                # Also clear isAllDay so a stale all-day flag cannot resurrect
                # the 1970 sentinel as a real (overdue) date after refresh.
                fields.update(dueDate="1970-01-01T00:00:00.000+0000", isAllDay=False)
            else:
                try:
                    # A date-only value on an existing *timed* task keeps its
                    # original time instead of silently flipping it to all-day.
                    timed_baseline = bool(self.baseline) and not task.get("isAllDay") and " " in self.original_due
                    all_day = len(due) == 10 and not timed_baseline
                    text = due + (self.original_due[10:] if timed_baseline and len(due) == 10 else "")
                    parsed = datetime.strptime(text, "%Y-%m-%d" if all_day else "%Y-%m-%d %H:%M")
                    task_zone = valid_zone(task.get("timeZone")) or self.tz
                    parsed = parsed.replace(tzinfo=task_zone)
                    if isinstance(task.get("startDate"), str) and task.get("startDate"):
                        start = datetime.fromisoformat(task["startDate"])
                        if start.tzinfo is None:
                            start = start.replace(tzinfo=task_zone)
                        if parsed < start:
                            raise ValueError("El vencimiento no puede ser anterior al inicio existente.")
                    fields.update(dueDate=parsed.strftime("%Y-%m-%dT%H:%M:%S%z"), isAllDay=all_day,
                                  timeZone=str(task_zone))
                except (ValueError, TypeError, AttributeError) as exc:
                    raise ValueError("Revisa el vencimiento: AAAA-MM-DD o AAAA-MM-DD HH:MM, posterior al inicio.") from exc
        if self.baseline:
            # Normalize empty optional fields only for comparison; never clear untouched data.
            return {k: v for k, v in fields.items() if (task.get(k) or ( [] if isinstance(v, list) else "")) != v
                    and not (k == "priority" and (task.get(k) or 0) == v)}
        return fields

    @on(Button.Pressed, "#save")
    def save_button(self):
        self.action_save()

    @work(group="save-task", exit_on_error=False)
    async def action_save(self):
        if self.busy:
            return
        if self.blocked:
            # Blocked after an uncertain outcome: allow retrying only once a
            # later successful refresh (new synced_at, uncertainty cleared)
            # has confirmed the server state, instead of staying stuck.
            svc = self.service
            if not (svc.online and not svc.uncertain
                    and svc.snapshot.get("synced_at") != self._blocked_synced_at):
                return
            self.blocked = False
            self.query_one("#save", Button).disabled = False
        try:
            fields = self.collect()
        except ValueError as exc:
            self.query_one("#editor-error", Static).update(str(exc))
            return
        if not fields:
            self.dismiss(False)
            return
        self.busy = True
        self.query_one("#save", Button).disabled = True
        self.query_one("#editor-error", Static).update("Guardando…")
        try:
            await self.service.mutate("update" if self.baseline else "create", self.baseline, fields)
        except APIError as exc:
            self.query_one("#editor-error", Static).update(str(exc))
            self.blocked = exc.uncertain
            self._blocked_synced_at = self.service.snapshot.get("synced_at") if self.blocked else None
        except Exception:  # noqa: BLE001 - worker boundary: report, never crash the editor
            self.query_one("#editor-error", Static).update("No se confirmó el guardado. Conserva tu texto y comprueba TickTick.")
            self.blocked = True
            self._blocked_synced_at = self.service.snapshot.get("synced_at")
        else:
            self.dismiss(True)
        finally:
            self.busy = False
            self.query_one("#save", Button).disabled = self.blocked

    @on(Button.Pressed, "#cancel")
    def cancel_button(self):
        self.action_cancel()

    def action_cancel(self):
        if not self.busy:
            self.dismiss(False)


HELP = """TickTick Terminal

Tab / Shift+Tab   Cambiar de panel
↑ / ↓            Recorrer tareas o navegación
Enter             Abrir los detalles
n / e             Nueva tarea / editar
x                 Completar (con confirmación)
/                 Buscar en la vista actual
Esc               Limpiar búsqueda / cerrar diálogo
r                 Actualizar
l                 Enfocar listas; mostrar navegación en terminal estrecha
?                 Esta ayuda
q                 Salir

La pantalla se actualiza en segundo plano. Sin conexión se conserva la última copia
y se suspenden las escrituras. Las operaciones no se reintentan automáticamente.
Hoy incluye las tareas vencidas. Próximos abarca hoy y seis días más.
Las etiquetas se obtienen de las tareas pendientes cargadas.

En Byobu, los atajos F2/F3/F4/F6/F9 quedan disponibles para Byobu.
Esta versión incluye agenda; calendario mensual y hábitos quedan para la siguiente etapa.
"""


class TickTickApp(App):
    TITLE = "TickTick Terminal"
    ENABLE_COMMAND_PALETTE = False
    CSS_PATH = "app.tcss"
    BINDINGS = [Binding("n", "new", "Nueva"), Binding("e", "edit", "Editar"),  # noqa: RUF012 - Textual bindings
                Binding("x", "complete", "Completar"), Binding("slash", "search", "Buscar"),
                Binding("r", "refresh", "Actualizar"), Binding("l", "lists", "Listas"),
                Binding("question_mark", "help", "Ayuda"), Binding("q", "quit", "Salir"),
                Binding("escape", "clear_search", show=False)]

    def __init__(self, service, *, interval=60, view=None, timezone_name=None, icons="auto"):
        self._plain_icons_filter = PlainIconsFilter(
            enabled=icons == "plain" or (
                icons == "auto" and bool(os.environ.get("TMUX") or os.environ.get("STY"))
            )
        )
        super().__init__()
        self.service = service
        self.interval = interval
        self.view = view or service.store.get("view", "today")
        self.tz = zone(timezone_name)
        self.tasks = []
        self.selected_id = None
        self._nav_signature = None
        self._rows_signature = None
        self._last_details = None
        self._refreshing = False
        self._mutating = False
        self._message = "Demostración · datos ficticios" if service.demo else "Conectando…"

    def get_line_filters(self):
        filters = super().get_line_filters()
        return [*filters, self._plain_icons_filter] if self._plain_icons_filter.enabled else filters

    def compose(self):
        yield Header(show_clock=True)
        with Horizontal(id="workspace"):
            with Vertical(id="tasks-panel"):
                yield Static("", id="view-title", markup=False)
                yield Input(placeholder="Buscar en esta vista… · Esc para limpiar", id="search")
                yield TaskTable(id="tasks", cursor_type="row", zebra_stripes=True)
                yield Static("", id="empty", markup=False)
            with VerticalScroll(id="details-panel"):
                yield Static("", id="details", markup=False)
            with Vertical(id="nav-panel"):
                yield Label("NAVEGACIÓN", id="nav-title")
                yield OptionList(id="navigation")
        yield Static("", id="sync-status", markup=False)
        yield Footer()

    def get_default_screen(self):
        return MainScreen()

    def on_mount(self):
        self.theme = "textual-dark"
        self.screen.set_class(self.size.width < 112, "compact")
        self.screen.set_class(self.size.width < 64, "narrow")
        self.screen.set_class(self.size.height < 18, "short")
        if self.service.demo:
            self.sub_title = "DEMOSTRACIÓN · datos ficticios"
        self.render_snapshot()
        # The first render can run before layout assigns real regions (the
        # table viewport width drives the column choice, and on some
        # platforms no resize event follows the initial layout). Re-render
        # once the first refresh completes so columns settle at true width.
        self.call_after_refresh(self.render_snapshot)
        self.query_one("#tasks", DataTable).focus()
        self.set_interval(self.interval, self.action_refresh)
        self.set_interval(20, self.render_snapshot)
        self.action_refresh()

    @property
    def project_names(self):
        return {p["id"]: p.get("name", p["id"]) for p in self.service.snapshot["projects"]}

    def render_snapshot(self):
        if not self.is_mounted:
            return
        snap = self.service.snapshot
        nav = [(k, v) for k, v in VIEWS.items()]
        nav += [("project:" + p["id"], "▸ " + p.get("name", p["id"])) for p in snap["projects"]]
        tags = sorted({tag for t in snap["tasks"] for tag in (t.get("tags") or [])})
        nav += [("tag:" + tag, "# " + tag) for tag in tags]
        if nav != self._nav_signature:
            options = self.query_one("#navigation", OptionList)
            options.clear_options()
            options.add_options([Option(Text(label, no_wrap=True, overflow="ellipsis"), id=key)
                                 for key, label in nav])
            if self.view not in dict(nav):
                self.view = "today"
            options.highlighted = [key for key, _ in nav].index(self.view)
            self._nav_signature = nav
        search = self.query_one("#search", Input).value
        self.tasks = select_tasks(snap["tasks"], self.view, search, self.tz)
        title = dict(nav).get(self.view, self.view)
        self.query_one("#view-title", Static).update(f"{title}  ·  {len(self.tasks)} tareas")
        table = self.query_one("#tasks", DataTable)
        rows = [(t["id"], str(t.get("title", "")), due_label(t, self.tz),
                 self.project_names.get(t.get("projectId"), "—"), t.get("priority", 0)) for t in self.tasks]
        # Use the laid-out viewport, excluding padding, borders and scrollbar gutter.
        laid_out = table.scrollable_content_region.width
        available = laid_out
        # Decide the project column from the terminal width alone: with the
        # fixed side panels (shown from 112/64 columns) a >=120-column
        # terminal always leaves a wide enough table viewport, whereas the
        # laid-out width is still 0 on the first render on some platforms
        # (Windows) and would wrongly drop the column until the next resize.
        show_project = self.size.width >= 120
        if available <= 0:
            # Transient estimate mirroring app.tcss panel widths/padding;
            # corrected on the next render once layout assigns real regions
            # (the signature is not cached for available == 0, see below).
            panels = (34 if self.size.width >= 112 else 0) + (27 if self.size.width >= 64 else 0)
            available = max(1, self.size.width - panels - 4)
        columns = [("", 1), ("Tarea", 0), ("Vence", 12)]
        if show_project:
            columns.append(("Lista", 16))
        title_width = max(1, available - sum(width for _, width in columns)
                          - 2 * table.cell_padding * len(columns))
        columns[1] = ("Tarea", title_width)
        signature = (rows, columns)
        if signature != self._rows_signature:
            previous_id, previous_row = self.selected_id, table.cursor_row
            previous_scroll = table.scroll_y
            table.clear(columns=True)
            for label, width in columns:
                table.add_column(label, width=width)
            for task_id, title, due, project, priority in rows:
                marker = Text("!" if priority == 5 else "•" if priority else "○",
                              style={5: "bold red", 3: "yellow", 1: "cyan"}.get(priority, "dim"))
                cells = [marker, Text(title, overflow="ellipsis", no_wrap=True), Text(due)]
                if show_project:
                    cells.append(Text(project, overflow="ellipsis", no_wrap=True))
                table.add_row(*cells, key=task_id)
            ids = [row[0] for row in rows]
            row = ids.index(previous_id) if previous_id in ids else min(previous_row, max(0, len(ids) - 1))
            table.move_cursor(row=row, column=0, animate=False, scroll=False)
            table.scroll_to(y=previous_scroll, animate=False, force=True)
            self.selected_id = ids[row] if ids else None
            # Do not cache a layout computed before the table had a real
            # width (laid_out == 0): the next render must recompute columns.
            self._rows_signature = signature if laid_out > 0 else None
        self.query_one("#empty", Static).update("No hay tareas en esta vista." if not rows else "")
        self.query_one("#empty").display = not rows
        self.show_details()
        self.update_status()

    def current_task(self):
        return next((t for t in self.tasks if t["id"] == self.selected_id), None)

    def show_details(self):
        if not self.is_mounted:
            return
        text = details_text(self.current_task(), self.project_names, self.tz)
        if text != self._last_details:
            try:
                self.query_one("#details", Static).update(text)
            except NoMatches:
                # A cursor event can arrive while screens are being
                # pushed/popped or unmounted (seen on slow Windows CI);
                # the next render will refresh the details then.
                return
            self._last_details = text

    def update_status(self):
        stamp = self.service.snapshot.get("synced_at")
        try:
            last = datetime.fromisoformat(stamp).astimezone(self.tz).strftime("%d/%m %H:%M:%S") if stamp else "todavía sin copia"
        except (ValueError, TypeError):
            last = "desconocida"
        self.query_one("#sync-status", Static).update(f"{self._message}  ·  Última lectura: {last}")

    @on(DataTable.RowHighlighted, "#tasks")
    def selected(self, event):
        self.selected_id = event.row_key.value
        self.show_details()

    @on(DataTable.RowSelected, "#tasks")
    def open_details(self):
        self.push_screen(InfoScreen(details_text(self.current_task(), self.project_names, self.tz)))

    @on(OptionList.OptionSelected, "#navigation")
    def navigate(self, event):
        self.view = event.option.id
        self.service.store.put("view", self.view)
        self.query_one("#search", Input).value = ""
        self.render_snapshot()
        self.screen_stack[0].remove_class("show-nav")
        self.query_one("#tasks", DataTable).focus()

    @on(Input.Changed, "#search")
    def search_changed(self):
        self.render_snapshot()

    @on(Input.Submitted, "#search")
    def search_submitted(self):
        self.query_one("#tasks", DataTable).focus()

    def action_search(self):
        self.query_one("#search", Input).focus()

    def action_clear_search(self):
        self.query_one("#search", Input).value = ""
        self.query_one("#tasks", DataTable).focus()

    def action_lists(self):
        self.screen_stack[0].add_class("show-nav")
        self.query_one("#navigation", OptionList).focus()

    def action_help(self):
        self.push_screen(InfoScreen(Text(HELP)))

    def action_quit(self):
        if self._mutating or (isinstance(self.screen, TaskEditor) and self.screen.busy):
            self.notify("Espera a que termine el guardado antes de salir.", severity="warning")
            return
        if isinstance(self.screen, TaskEditor):
            self.notify("Cierra primero el editor con Esc o guarda con Ctrl+S.")
            return
        self.exit()

    @work(group="sync", exit_on_error=False)
    async def action_refresh(self):
        if self._refreshing or self._mutating:
            return
        self._refreshing = True
        try:
            changed = await self.service.refresh()
            if changed:
                self._message = "Demostración · datos ficticios" if self.service.demo else f"Conectado · actualización cada {self.interval} s"
                self.render_snapshot()
        except APIError as exc:
            self._message = str(exc)
        except Exception:  # noqa: BLE001 - background worker: surface status, keep last cache
            self.service.online = False
            self._message = "No se pudo actualizar la copia local. Comprueba la conexión y el espacio disponible."
        finally:
            self._refreshing = False
            self.update_status()

    def can_write(self):
        if not self.service.online or self.service.uncertain:
            self.notify("Actualiza la conexión antes de modificar tareas.", severity="warning")
            return False
        return not self._mutating

    def task_writable(self, task):
        project = next((p for p in self.service.snapshot["projects"] if p["id"] == task["projectId"]), {})
        if project.get("permission") == "read":
            self.notify("Esta lista es de solo lectura.", severity="warning")
            return False
        return True

    def action_new(self):
        if not self.can_write():
            return
        if not any(p.get("permission") != "read" and p.get("kind") != "NOTE" for p in self.service.snapshot["projects"]):
            self.notify("No hay listas de tareas disponibles para escritura.", severity="warning")
            return
        self.push_screen(TaskEditor(self.service, self.tz,
                                    project_id=self.view[8:] if self.view.startswith("project:") else None), self.edited)

    def action_edit(self):
        task = self.current_task()
        if task and self.can_write() and self.task_writable(task):
            self.push_screen(TaskEditor(self.service, self.tz, task=task), self.edited)

    def edited(self, saved):
        if saved:
            self.notify("Guardado confirmado. Actualizando la vista…")
            self.action_refresh()

    def action_complete(self):
        task = self.current_task()
        if task and self.can_write() and self.task_writable(task):
            baseline = deepcopy(task)
            self.push_screen(ConfirmScreen(baseline), lambda yes: self.complete_confirmed(baseline) if yes else None)

    @work(group="complete", exit_on_error=False)
    async def complete_confirmed(self, task):
        if self._mutating:
            return
        self._mutating = True
        try:
            await self.service.mutate("complete", task)
            self.notify("Tarea completada en TickTick." if not self.service.demo else "Ejemplo completado.")
        except APIError as exc:
            self.notify(str(exc), severity="error", timeout=12)
        except Exception:  # noqa: BLE001 - worker boundary: notify, never crash the UI
            self.notify("No se confirmó la operación. Actualiza y comprueba TickTick.", severity="error")
        finally:
            self._mutating = False
            self.action_refresh()
