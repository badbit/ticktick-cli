from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from time import monotonic
from uuid import uuid4

from .api import APIError


def demo_snapshot():
    today = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    projects = [{"id": "demo-work", "name": "Trabajo", "permission": "write"},
                {"id": "demo-personal", "name": "Personal", "permission": "write"}]
    examples = [("Preparar la próxima clase", 0, 5, "docencia"),
                ("Revisar el borrador del artículo", -1, 3, "escritura"),
                ("Leer veinte minutos", 0, 1, "lectura"),
                ("Planear la semana", 2, 0, "personal"),
                ("Ordenar las notas de lectura", None, 0, "lectura")]
    tasks = []
    for i, (title, delta, priority, tag) in enumerate(examples):
        tasks.append({"id": f"demo-{i}", "projectId": projects[i % 2]["id"], "title": title,
                      "content": "Ejemplo ficticio. El modo demostración no conecta con tu cuenta.",
                      "status": 0, "priority": priority, "tags": [tag], "isAllDay": True,
                      "dueDate": (today + timedelta(days=delta)).isoformat() if delta is not None else None})
    return {"projects": projects, "tasks": tasks, "synced_at": datetime.now(timezone.utc).isoformat()}


class Service:
    def __init__(self, api, store, *, demo=False):
        self.api, self.store, self.demo = api, store, demo
        self.snapshot = demo_snapshot() if demo else store.get("snapshot", {"projects": [], "tasks": [], "synced_at": None})
        self.online = demo
        self.lock = asyncio.Lock()
        self.retry_at = 0.0
        self.failures = 0
        self.uncertain = False

    async def refresh(self):
        async with self.lock:
            if monotonic() < self.retry_at:
                return False
            try:
                snapshot = deepcopy(self.snapshot) if self.demo else await self.api.snapshot()
                snapshot["synced_at"] = datetime.now(timezone.utc).isoformat()
                self.store.put("snapshot", snapshot)
                self.snapshot, self.online = snapshot, True
                self.failures = 0
                self.uncertain = False
                return True
            except APIError as exc:
                self.online = False
                self.failures += 1
                self.retry_at = monotonic() + max(exc.retry_after, min(300, 15 * 2 ** min(self.failures - 1, 5)))
                raise

    async def mutate(self, operation, baseline=None, fields=None):
        async with self.lock:
            if not self.online or self.uncertain or monotonic() < self.retry_at:
                raise APIError("Actualiza la conexión antes de guardar. El borrador sigue abierto.")
            try:
                if self.demo:
                    if operation == "create":
                        self.snapshot["tasks"].append({"id": uuid4().hex, "status": 0, **fields})
                    else:
                        target = next(t for t in self.snapshot["tasks"] if t["id"] == baseline["id"])
                        target.update({"status": 2} if operation == "complete" else fields)
                elif operation == "create":
                    await self.api.create(fields)
                elif operation == "update":
                    await self.api.update(baseline, fields)
                elif operation == "complete":
                    await self.api.complete(baseline)
                else:
                    raise ValueError(operation)
            except APIError as exc:
                self.uncertain = exc.uncertain
                if exc.retry_after:
                    self.retry_at = monotonic() + exc.retry_after
                raise
            # The remote write is confirmed. A later refresh failure must not invite a retry.
            return True

