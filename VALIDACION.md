# Validación de la primera versión

Fecha: 2026-12-14. Python 3.12.16 en Linux; CI en GitHub Actions.

- 60 pruebas aprobadas con `pytest -q` en local (incluye regresiones de caché corrupta,
  tokens inválidos, fechas no textuales/zonas inválidas, validación CLI y
  semántica de fechas del editor).
- CI verde en los 6 jobs: Ubuntu, macOS y Windows con Python 3.11 y 3.12
  (`.github/workflows/tests.yml`). En Windows se corrigieron dos fallos que
  solo aparecían allí: la columna de proyecto no aparecía al abrir a 140
  columnas y `show_details()` lanzaba `NoMatches` con eventos de cursor
  durante el redimensionado.
- Entrada y salida de pantalla completa comprobadas en una terminal PTY.
- `scripts/terminal_smoke.py`: demostración comprobada en un servidor tmux aislado,
  sin cargar la configuración del usuario: abrir, crear formulario, cancelar y salir.
- Wheel `dist/ticktick_terminal-0.1.0-py3-none-any.whl` instalado en un directorio temporal
  fuera del checkout. Importación, recurso CSS y apertura de la interfaz comprobados.
- Capturas de demostración revisadas a 140 y 80 columnas; pruebas de distribución también
  a 55 y 100. Archivos en `artifacts/`; se regeneran con `scripts/preview.py`.
- Dependencias sin conflictos detectados por `pip check`.

## Límites de la comprobación

No había un token configurado para este cliente al terminar. Las operaciones HTTP se
validaron con respuestas simuladas, no contra una cuenta real. No se crearon, editaron ni
completaron tareas reales. Para comprobar la cuenta: `ticktick-tui login`,
`ticktick-tui check` y después abrir la interfaz.

Las comprobaciones manuales anteriores (PTY, tmux, wheel y capturas) están hechas solo
en Linux; macOS y Windows están cubiertos por la CI automatizada, no por pruebas manuales
de terminal. El proyecto es un repositorio Git con remoto (`badbit/ticktick-cli`).

La entrega cubre tareas, listas para navegación, etiquetas de tareas pendientes, búsqueda,
detalles y agenda cronológica. Calendario mensual/semanal, hábitos y gestión avanzada
continúan pendientes; véase el alcance detallado en README.md.
