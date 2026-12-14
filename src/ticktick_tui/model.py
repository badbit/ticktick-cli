from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tzlocal import get_localzone

Task = dict[str, Any]
PRIORITIES = {0: "Sin prioridad", 1: "Baja", 3: "Media", 5: "Alta"}
VIEWS = {"today": "Hoy y vencidas", "overdue": "Vencidas", "upcoming": "Próximos 7 días",
         "all": "Todas las pendientes", "agenda": "Agenda"}


def valid_zone(name) -> ZoneInfo | None:
    """ZoneInfo for an explicit IANA name, or None if absent/invalid/not a string."""
    if not isinstance(name, str) or not name:
        return None
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        return None


def zone(name: str | None = None):
    # Viewer-zone helper: an explicit valid name wins, else the local zone.
    # Per-task code must use valid_zone() so a corrupt task zone is detectable
    # instead of silently shifting the displayed day.
    explicit = valid_zone(name)
    if explicit is not None:
        return explicit
    try:
        return get_localzone()
    except Exception:
        return datetime.now().astimezone().tzinfo or timezone.utc


def task_datetime(task: Task, tz=None) -> datetime | None:
    value = task.get("dueDate") or task.get("startDate")
    if not isinstance(value, str) or not value:
        return None
    task_zone = valid_zone(task.get("timeZone"))
    if task.get("timeZone") and task_zone is None:
        return None  # Unrecognised task zone: show "Fecha no reconocida", don't guess.
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=task_zone or zone())
        # All-day dates are calendar dates in the task zone, not in the viewer zone.
        target = task_zone if (task.get("isAllDay") and task_zone) else (tz or zone())
        return parsed.astimezone(target)
    except (ValueError, TypeError, AttributeError):
        return None


def day_of(task: Task, tz=None) -> date | None:
    dt = task_datetime(task, tz)
    return dt.date() if dt else None


def due_label(task: Task, tz=None) -> str:
    dt = task_datetime(task, tz)
    if dt is None:
        return "Sin fecha" if not (task.get("dueDate") or task.get("startDate")) else "Fecha no reconocida"
    return dt.strftime("%d/%m/%Y" if task.get("isAllDay") else "%d/%m %H:%M")


def select_tasks(tasks: list[Task], view: str, search: str = "", tz=None,
                 today: date | None = None) -> list[Task]:
    today = today or datetime.now(tz or zone()).date()
    selected = []
    for task in tasks:
        if task.get("status", 0) != 0:
            continue
        day = day_of(task, tz)
        if view == "today" and not (day and day <= today):
            continue
        if view == "overdue" and not (day and day < today):
            continue
        if view == "upcoming" and not (day and today <= day < today + timedelta(days=7)):
            continue
        if view == "agenda" and not day:
            continue
        if view.startswith("project:") and task.get("projectId") != view[8:]:
            continue
        if view.startswith("tag:") and view[4:] not in (task.get("tags") or []):
            continue
        haystack = " ".join(str(task.get(k) or "") for k in ("title", "content", "desc", "tags"))
        if search.casefold() not in haystack.casefold():
            continue
        selected.append(task)
    return sorted(selected, key=lambda t: (
        day_of(t, tz) or date.max,
        (task_datetime(t, tz).strftime("%H:%M") if task_datetime(t, tz) else ""),
        -int(t.get("priority") or 0), t.get("sortOrder") or 0, str(t.get("id")),
    ))
