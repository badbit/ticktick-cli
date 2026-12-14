from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

API_URL = "https://api.ticktick.com/open/v1/"


class APIError(Exception):
    def __init__(self, message: str, *, uncertain=False, retry_after=0):
        super().__init__(message)
        self.uncertain = uncertain
        self.retry_after = retry_after


class ConflictError(APIError):
    pass


def resource(value: str) -> str:
    return quote(str(value), safe="")


class TickTickAPI:
    def __init__(self, token: str, *, transport=None):
        # httpx raises (UnicodeEncodeError/ValueError) on non-ASCII or control
        # characters in headers; surface that as APIError so callers show a
        # clean message instead of a traceback.
        if not token or not token.isascii() or any(c.isspace() or ord(c) < 0x20 for c in token):
            raise APIError("Token no válido: debe ser texto ASCII sin espacios ni saltos de línea.")
        self.client = httpx.AsyncClient(
            base_url=API_URL, headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(20, connect=10), transport=transport,
            follow_redirects=False,
        )

    async def close(self):
        await self.client.aclose()

    async def request(self, method, path, **kwargs):
        write = method != "GET"
        try:
            response = await self.client.request(method, path, **kwargs)
        except httpx.TransportError as exc:
            message = ("Sin respuesta del servidor. La operación podría haberse aplicado; "
                       "actualiza y comprueba antes de volver a intentarlo." if write else
                       "Sin conexión con TickTick. Se conserva la última copia local.")
            raise APIError(message, uncertain=write) from exc
        if response.status_code in (401, 403):
            raise APIError("TickTick rechazó el acceso. Revisa el token o los permisos de la lista.")
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "60")
            try:
                delay = max(1, int(retry))
            except ValueError:
                try:
                    delay = max(1, int((parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()))
                except (TypeError, ValueError, OverflowError):
                    delay = 60
            raise APIError(f"Límite de TickTick alcanzado. Reintento de lectura en {delay} s.", retry_after=delay)
        if not response.is_success:
            # Never render raw response bodies, URLs or authentication headers.
            uncertain = write and (response.status_code >= 500 or response.status_code == 408)
            raise APIError(f"TickTick respondió HTTP {response.status_code}. " +
                           ("Resultado incierto: actualiza antes de repetir." if uncertain else "No se confirmó la operación."),
                           uncertain=uncertain)
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise APIError("Respuesta no reconocida de TickTick. Actualiza antes de repetir.", uncertain=write) from exc

    async def snapshot(self):
        projects = await self.request("GET", "project")
        if not isinstance(projects, list) or any(not isinstance(p, dict) or not p.get("id") for p in projects):
            raise APIError("Formato de listas no reconocido; se conserva la copia anterior.")
        projects = [p for p in projects if not p.get("closed")]
        semaphore = asyncio.Semaphore(3)

        async def load(project):
            async with semaphore:
                data = await self.request("GET", f"project/{resource(project['id'])}/data")
            if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
                raise APIError("Formato de tareas no reconocido; no se reemplazó la copia local.")
            tasks = []
            for task in data["tasks"]:
                if not isinstance(task, dict) or not task.get("id"):
                    raise APIError("TickTick devolvió una tarea sin identificador.")
                tasks.append({**task, "projectId": task.get("projectId") or project["id"]})
            return tasks

        results = await asyncio.gather(*(load(p) for p in projects), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result
        # Commit a complete snapshot only after every list was successfully read.
        return {"projects": projects, "tasks": [t for group in results for t in group],
                "synced_at": datetime.now(timezone.utc).isoformat()}

    async def task(self, task):
        result = await self.request("GET", f"project/{resource(task['projectId'])}/task/{resource(task['id'])}")
        if not isinstance(result, dict) or result.get("id") != task["id"]:
            raise APIError("No se pudo comprobar la versión actual de la tarea.")
        return result

    async def create(self, fields):
        return await self.request("POST", "task", json=fields)

    async def update(self, baseline, changes):
        fresh = await self.task(baseline)
        # Compare edited fields plus completion state. Send only changed fields.
        watched = set(changes) | {"status", "projectId"}
        if any(fresh.get(k) != baseline.get(k) for k in watched):
            raise ConflictError("La tarea cambió en TickTick. Conserva tu texto, actualiza y vuelve a abrirla.")
        return await self.request("POST", f"task/{resource(baseline['id'])}",
                                  json={"id": fresh["id"], "projectId": fresh["projectId"], **changes})

    async def complete(self, baseline):
        fresh = await self.task(baseline)
        watched = {"title", "content", "desc", "items", "status", "projectId", "startDate", "dueDate", "repeatFlag"}
        if any(fresh.get(k) != baseline.get(k) for k in watched):
            raise ConflictError("La tarea cambió en TickTick. Actualiza y revisa antes de completarla.")
        return await self.request("POST", f"project/{resource(fresh['projectId'])}/task/{resource(fresh['id'])}/complete")

