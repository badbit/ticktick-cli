"""Verifica contra la cuenta real que borrar la fecha limpia la tarea.

Crea una tarea desechable con vencimiento mañana, le borra la fecha con la
estrategia indicada (el centinela 1970 que usa el editor, o null), relee la
tarea del servidor y la completa para no dejarla pendiente. No imprime el
token. Uso: python scripts/verify_clear_date.py [--null]
"""
import argparse
import asyncio
from datetime import UTC, datetime, timedelta

from ticktick_tui.api import TickTickAPI
from ticktick_tui.auth import get_token

SENTINEL = "1970-01-01T00:00:00.000+0000"
TITLE = "ticktick-cli: prueba de borrado de fecha (se completa sola)"


async def find_created(api, project_id):
    snapshot = await api.snapshot()
    matches = [t for t in snapshot["tasks"]
               if t.get("title") == TITLE and t.get("projectId") == project_id and t.get("status", 0) == 0]
    if not matches:
        raise RuntimeError("No se encontró la tarea recién creada al releer las listas.")
    return matches[-1]


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--null", action="store_true",
                        help="Borrar con dueDate=null en vez del centinela 1970")
    args = parser.parse_args()
    token = get_token()
    if not token:
        print("Sin token disponible: ejecuta antes `ticktick-tui login`.")
        return 1
    api = TickTickAPI(token)
    try:
        projects = await api.request("GET", "project")
        writable = [p for p in projects
                    if not p.get("closed") and p.get("permission") != "read" and p.get("kind") != "NOTE"]
        if not writable:
            print("No hay ninguna lista escribible para la prueba.")
            return 1
        project = writable[0]
        print(f"Lista de prueba: {project.get('name', project['id'])}")
        due = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S+0000")
        created = await api.create({
            "title": TITLE, "projectId": project["id"], "dueDate": due,
            "isAllDay": False, "timeZone": "UTC",
            "content": "Desechable: creada por verify_clear_date.py; se completa al terminar.",
        })
        ref = created if isinstance(created, dict) and created.get("id") else await find_created(api, project["id"])
        baseline = await api.task(ref)
        print(f"Creada tarea {baseline['id']} con dueDate={baseline.get('dueDate')}")
        clearing = {"dueDate": None if args.null else SENTINEL, "isAllDay": False}
        await api.update(baseline, clearing)
        fresh = await api.task(baseline)
        print(f"Tras borrar: dueDate={fresh.get('dueDate')!r} startDate={fresh.get('startDate')!r} "
              f"isAllDay={fresh.get('isAllDay')!r}")
        cleared = not fresh.get("dueDate")
        print("RESULTADO:", "OK - la fecha quedó borrada en el servidor" if cleared else
              "FALLO - el servidor conserva una fecha (centinela guardado literal u omitido)"
              if str(fresh.get("dueDate", "")).startswith("1970-01-01") or fresh.get("dueDate") == due else
              "FALLO - el servidor devolvió otra fecha")
        try:
            await api.complete(fresh)
            print("Limpieza: tarea de prueba completada (no queda pendiente).")
        except Exception as exc:  # noqa: BLE001 - cleanup failure must not hide the verdict
            print(f"Limpieza: no se pudo completar la tarea de prueba ({exc}); complétala a mano.")
        return 0 if cleared else 2
    finally:
        await api.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
