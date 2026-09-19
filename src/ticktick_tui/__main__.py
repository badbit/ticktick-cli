from __future__ import annotations

import argparse
import asyncio
from getpass import getpass
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import __version__
from .api import APIError, TickTickAPI
from .auth import get_token, save_token
from .model import VIEWS


def parser():
    p = argparse.ArgumentParser(description="TickTick a pantalla completa. Compatible con Byobu.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--demo", action="store_true", help="Ejemplos ficticios; no conecta ni guarda cambios de tu cuenta")
    p.add_argument("--interval", type=int, default=60, metavar="SEGUNDOS", help="Actualización automática (mínimo 30; predeterminado 60)")
    p.add_argument("--view", help="Vista inicial: today, overdue, upcoming, all, agenda, project:ID o tag:NOMBRE")
    p.add_argument("--timezone", help="Zona IANA, por ejemplo America/Tijuana; por defecto la del equipo")
    p.add_argument("--icons", choices=("auto", "plain", "unicode"), default="auto",
                   help="Iconos: auto usa marcadores de texto en Byobu/tmux; unicode conserva los emojis")
    commands = p.add_subparsers(dest="command")
    commands.add_parser("login", help="Introducir token oculto y guardarlo en el almacén seguro del sistema")
    commands.add_parser("check", help="Comprobar conexión mediante lectura; no modifica tareas")
    return p


async def probe(token):
    api = TickTickAPI(token)
    try:
        projects = await api.request("GET", "project")
        if not isinstance(projects, list):
            raise APIError("TickTick devolvió una respuesta no reconocida.")
        return len(projects)
    finally:
        await api.close()


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if args.interval < 30:
        p.error("--interval debe ser de al menos 30 segundos")
    if args.view and args.view not in VIEWS and not args.view.startswith(("project:", "tag:")):
        p.error("--view no reconocido")
    if args.timezone:
        try:
            ZoneInfo(args.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            p.error("Zona horaria no reconocida; usa un nombre IANA como America/Tijuana")
    if args.demo and args.command:
        p.error("--demo solo se utiliza al abrir la interfaz")
    if args.command == "login":
        if not sys.stdin.isatty():
            print("Ejecuta login desde una terminal interactiva para introducir el token de forma oculta.", file=sys.stderr)
            return 1
        print("En TickTick web: Configuración → Cuenta → API Token.\n"
              "El token se introduce aquí de forma oculta; no lo pegues en el chat.")
        try:
            token = getpass("Token de TickTick: ").strip()
            if not token:
                raise ValueError("No se introdujo un token.")
            count = asyncio.run(probe(token))
            save_token(token)
        except (APIError, ValueError, RuntimeError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        except (EOFError, KeyboardInterrupt):
            print("\nInicio de sesión cancelado.", file=sys.stderr)
            return 1
        except Exception:
            print("No se pudo guardar el token en el almacén seguro del sistema.", file=sys.stderr)
            return 1
        print(f"Conexión comprobada ({count} listas). Token guardado en el almacén del sistema.")
        return 0
    token = None if args.demo else get_token()
    if not args.demo and not token:
        print("Primero ejecuta: ticktick-tui login\n"
              "También puedes usar TICKTICK_API_TOKEN o probar: ticktick-tui --demo", file=sys.stderr)
        return 1
    if args.command == "check":
        try:
            count = asyncio.run(probe(token))
        except APIError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"Conexión correcta. {count} listas accesibles; no se modificó ninguna tarea.")
        return 0
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Abre la interfaz desde una terminal interactiva (también funciona dentro de Byobu).", file=sys.stderr)
        return 1
    from .app import TickTickApp
    from .service import Service
    from .storage import Store, cache_path

    async def run():
        store = Store(None if args.demo else cache_path(token))
        api = None if args.demo else TickTickAPI(token)
        try:
            service = Service(api, store, demo=args.demo)
            await TickTickApp(service, interval=args.interval, view=args.view,
                             timezone_name=args.timezone, icons=args.icons).run_async()
        finally:
            if api:
                await api.close()
            store.close()

    try:
        asyncio.run(run())
    except (OSError, KeyboardInterrupt):
        print("\nInterfaz cerrada. Si hubo un fallo de disco, comprueba el directorio de datos.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
