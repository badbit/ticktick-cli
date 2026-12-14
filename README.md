# TickTick Terminal

Cliente independiente de TickTick a **pantalla completa**, en español, construido con
Python y Textual para Linux, macOS y Windows. Puede permanecer abierto en una terminal
maximizada o en una ventana de Byobu. Usa la **API pública oficial** de TickTick.

## Primera versión

- Tareas a la izquierda, detalles en el centro y navegación a la derecha.
- Hoy y vencidas, vencidas, próximos siete días, todas las pendientes y agenda cronológica.
- Listas y etiquetas de las tareas cargadas; búsqueda dentro de la vista actual.
- Crear y editar título, notas, fecha de vencimiento, prioridad y etiquetas.
- Completar con confirmación; TickTick resuelve las repeticiones.
- Actualización automática sin bloquear el teclado; conserva la selección y desplazamiento.
- Copia local para consulta sin conexión; reconexión con espera creciente.
- Detalles ocultos en ventanas menores de 112 columnas, accesibles con Enter.
- En ventanas menores de 64 columnas, `l` abre la navegación.
- En ventanas menores de 18 filas, se compactan los márgenes y encabezados para mantener visibles las tareas.

## Instalación

Requiere Python 3.11 o posterior. Desde este directorio:

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/ticktick-tui --demo
```

En Windows (PowerShell):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\ticktick-tui.exe --demo
```

Para una instalación aislada con el comando disponible en el PATH, si tienes `pipx`:

```sh
pipx install .
```

## Conectar tu cuenta

En [TickTick web](https://ticktick.com/webapp/), abre **Configuración → Cuenta → API Token**.
Genera un token y ejecuta:

```sh
.venv/bin/ticktick-tui login
.venv/bin/ticktick-tui check
.venv/bin/ticktick-tui
```

`login` solicita el token sin mostrarlo, comprueba el acceso mediante una lectura y lo
guarda en Secret Service (Linux), Keychain (macOS) o Credential Manager (Windows).
No hay archivo de credenciales en texto plano ni argumento de línea de comandos para tokens.
En un equipo sin almacén de credenciales se admite la variable `TICKTICK_API_TOKEN`.
Si la variable está definida, **tiene prioridad** sobre el token guardado por `login`:
un token antiguo exportado en el shell puede sombrear uno recién guardado (elimínala o
actualízala si tras `login` la app sigue sin reconocer la cuenta).
No pegues tu token en el chat, en scripts versionados ni como argumento de un comando.

La autorización de un conector de TickTick dentro de otro programa no se transfiere
automáticamente a este cliente. El modo `--demo` utiliza datos ficticios y memoria temporal;
no accede a credenciales ni a tu cuenta.

## Uso permanente y Byobu

```sh
.venv/bin/ticktick-tui --view today --interval 60 --timezone America/Tijuana
```

Abre una ventana de Byobu y ejecuta ese comando. La aplicación ocupa toda esa ventana.
Puedes cambiar a otras o desconectar Byobu dejando el proceso activo, mientras el equipo
siga encendido. No se instala autoinicio ni un servicio del sistema.

Si omites `--view`, se restaura la última vista seleccionada para ese token.
`--interval` admite 30 segundos o más; con muchas listas conviene ampliarlo.
La zona horaria predeterminada es la del equipo. Las fechas de día completo se interpretan
en la zona de la tarea; las tareas con hora se muestran en la zona de visualización.

| Tecla | Acción |
|---|---|
| Tab / Shift+Tab | Cambiar de panel |
| Flechas | Recorrer tareas o navegación |
| Enter | Abrir detalles / seleccionar vista |
| n / e | Crear / editar tarea |
| x | Completar con confirmación |
| / | Buscar en la vista |
| Esc | Limpiar búsqueda / cerrar diálogo |
| Ctrl+S | Guardar en el editor |
| r / l | Actualizar / enfocar listas |
| ? / q | Ayuda / salir |

Los atajos no dependen de F2/F3/F4/F6/F9, utilizadas por Byobu.

Dentro de Byobu/tmux o GNU Screen, los emojis se muestran como marcadores `*` para
evitar bordes desalineados cuando la terminal y el multiplexor calculan anchos
distintos. Esto afecta solo al dibujo: los nombres, el contenido y los valores del
editor se conservan íntegros. `--icons unicode` permite mostrar los emojis originales;
`--icons plain` fuerza los marcadores también fuera de Byobu. Las listas largas se
abrevian en una sola línea en la navegación.

## Sincronización y límites de esta entrega

La lectura consulta las listas abiertas y sus tareas pendientes. Solo reemplaza la copia
local cuando todas las listas se descargan correctamente. El sondeo periódico recoge
cambios hechos desde el móvil o la web; no es sincronización push instantánea.

Las escrituras se envían inmediatamente. Antes de editar o completar se vuelve a leer la
tarea para detectar conflictos. La edición envía únicamente los campos modificados.
Esta comprobación reduce conflictos, pero **no garantiza atomicidad** frente a otro cambio
que ocurra entre la lectura y la escritura: la API documentada no proporciona aquí una
escritura condicional que podamos garantizar.

Sin conexión se puede consultar la última copia, pero no guardar. No hay cola de edición
offline. Una escritura sin respuesta se marca como incierta y no se reintenta; comprueba
TickTick antes de repetirla. Los borradores del formulario son temporales y se pierden al
cancelar o cerrar el proceso. Los campos no editables, como recurrencias y recordatorios,
se muestran y no se envían al cambiar únicamente el título o las notas.

Si la caché local está corrupta o tiene un formato no reconocido, se descarta y se
vuelve a descargar la copia completa al abrir la app (no se pierden datos del servidor).

La caché contiene tareas privadas **sin cifrar** en el directorio de datos de la aplicación
(`~/.local/share/ticktick-terminal` en Linux; rutas nativas en macOS/Windows), separada por
token y con permisos restringidos en Unix. No contiene el token. Mantén esas bases locales
a cada equipo. Rotar el token crea otra caché; no borra automáticamente la anterior.

Pendientes para siguientes versiones: calendario mensual/semanal, hábitos, edición de
subtareas y recurrencias, gestión de listas/etiquetas, mover/eliminar tareas, historial de
completadas, filtros guardados y empaquetado en ejecutables. Agenda es una lista cronológica,
no la vista mensual. La primera versión no pretende cubrir aún todas las opciones de TickTick.

## Desarrollo y comprobación

```sh
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

Las pruebas ejercitan el teclado y los diálogos de Textual, la API con respuestas simuladas,
conflictos, fallos de red, aislamiento de caché y fechas. No escriben en una cuenta real.
La compatibilidad de ejecución debe comprobarse también en macOS y Windows antes de una
publicación para esos sistemas.

Fuentes: [TickTick Open API](https://developer.ticktick.com/docs/openapi.md),
[Textual](https://textual.textualize.io/).
