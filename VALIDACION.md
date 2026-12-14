# Validación de la primera versión

Fecha: 2026-12-14. Python 3.12.16 en Linux; CI en GitHub Actions.

- 69 pruebas aprobadas con `pytest -q` en local, en Python 3.12 y 3.14 (incluye
  regresiones de caché corrupta, tokens inválidos, fechas no textuales/zonas
  inválidas, validación CLI, semántica de fechas del editor, flujo `login`,
  `Retry-After` en formato fecha HTTP y permisos de la caché).
- CI en GitHub Actions (`.github/workflows/tests.yml`, actions v7): Ubuntu, macOS y
  Windows con Python 3.11–3.14. En Windows se corrigieron dos fallos que solo
  aparecían allí: la columna de proyecto no aparecía al abrir a 140 columnas y
  `show_details()` lanzaba `NoMatches` con eventos de cursor durante el redimensionado.
- El centinela `1970-01-01T00:00:00.000+0000` para borrar la fecha al editar quedó
  **confirmado contra una cuenta real** el 2026-12-14 con `scripts/verify_clear_date.py`:
  crea una tarea desechable, borra su fecha, la relee del servidor (`dueDate=None`)
  y la completa para no dejarla pendiente. No aparece en la documentación oficial
  de la OpenAPI, pero el servidor lo interpreta como "sin fecha".
- Entrada y salida de pantalla completa comprobadas en una terminal PTY.
- `scripts/terminal_smoke.py`: demostración comprobada en un servidor tmux aislado,
  sin cargar la configuración del usuario: abrir, crear formulario, cancelar y salir.
- Wheel `dist/ticktick_terminal-0.1.0-py3-none-any.whl` instalado en un directorio temporal
  fuera del checkout. Importación, recurso CSS y apertura de la interfaz comprobados.
- Capturas de demostración revisadas a 140 y 80 columnas; pruebas de distribución también
  a 55 y 100. Archivos en `artifacts/`; se regeneran con `scripts/preview.py`.
- Dependencias sin conflictos detectados por `pip check`.

## Límites de la comprobación

La única operación de escritura confirmada contra una cuenta real es el borrado de
fecha descrito arriba (tarea desechable, ya completada). El resto de operaciones HTTP
(crear, editar otros campos, completar) se validaron con respuestas simuladas, no
contra una cuenta real. Para comprobar la cuenta: `ticktick-tui login`,
`ticktick-tui check` y después abrir la interfaz.

Las comprobaciones manuales anteriores (PTY, tmux, wheel y capturas) están hechas solo
en Linux; macOS y Windows están cubiertos por la CI automatizada, no por pruebas manuales
de terminal. El proyecto es un repositorio Git con remoto (`badbit/ticktick-cli`).

La entrega cubre tareas, listas para navegación, etiquetas de tareas pendientes, búsqueda,
detalles y agenda cronológica. Calendario mensual/semanal, hábitos y gestión avanzada
continúan pendientes; véase el alcance detallado en README.md.
