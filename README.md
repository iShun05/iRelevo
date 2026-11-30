<p align="center"><img src="assets/logo.svg" width="128" alt="Logo de iRelevo"></p>
<h1 align="center">iRelevo</h1>
<p align="center">Split the work. Keep it moving.</p>
<p align="center">[iNexo](https://github.com/iShun05/Nexo) · [iNexoTTY](https://github.com/iShun05/iNexoTTY) · **iRelevo**</p>
<p align="center"><img src="docs/captura.png" width="900" alt="iRelevo con datos de ejemplo"></p>
**Versión actual:** 0.4.0 · extensión local de Claude Desktop para macOS (Python 3)

Prepara, aprueba, ejecuta y retoma el reparto de una tarea entre varias IA. Descarga `irelevo.mcpb` desde la [última versión](https://github.com/iShun05/iRelevo/releases/latest).

## instalación

1. abre el archivo `irelevo.mcpb` e instala la extensión en Claude Desktop. requiere macOS y Python 3.
2. conecta tus cuentas en las CLI. usa `claude auth login`, `codex login` y `agy` según los proveedores que quieras utilizar. la sesión de Claude Desktop y la de Claude Code pueden ser distintas.
3. comprueba la conexión con `python3 server.py status` o pide a Claude que llame a `team_status`.
4. para una prueba inicial, escribe «usa team_demo y enséñame el dossier de prueba». autorízalo desde el Mac y después pide el resultado con team_progress. la simulación no contacta con los proveedores.
5. añade estas instrucciones en **Ajustes → Tu Claude → Instrucciones** si quieres que se apliquen por defecto.

> ante tareas que me pidas ejecutar, llama primero a team_plan. divide el trabajo en subtareas con entregables y dependencias. reserva critical a las tareas que requieran un modelo de frontera. muestra el dossier con proveedor, modelo, estado de cuota, rango de tokens y dependencias. espera a que yo apruebe. al confirmar, llama a team_approve para que yo autorice en la ventana del mac. consulta team_progress para continuar. si se pausa, muestra el motivo y pide autorización antes de reanudar.

Claude interpreta estas instrucciones. la extensión controla las ejecuciones que pasan por ella. cada dossier recibe un identificador independiente. indica «solo Claude y Codex» u otra combinación al pedir el dossier para elegir los participantes de esa ejecución.

## proveedores y modelos

edita `~/Library/Application Support/Claude Team/providers.json`. puedes desactivar proveedores con enabled. usa identificadores reales de tus cuentas. Codex consulta el catálogo del App Server e intenta elegir Luna, Sol y Astra si figuran allí. consulta `agy models` para copiar el identificador de Hydrogen si está disponible. puedes usar el mismo modelo en varios niveles si es el único habilitado. Claude empieza con Haiku, Sonnet y Opus. puedes cambiar critical a Fable si está disponible en tu cuenta.

```json
{
  "claude": {"enabled": true, "models": {"basic": "haiku", "standard": "sonnet", "critical": "opus"}},
  "codex": {"enabled": true},
  "antigravity": {"enabled": false},
  "otro-proveedor": {
    "enabled": false,
    "command": ["/ruta/al/adaptador"],
    "models": {"basic": "modelo-rapido", "standard": "modelo-general"}
  }
}
```

el adaptador recibe por stdin un JSON con model y prompt. devuelve por stdout un JSON con answer y, si existe, usage. un código de salida distinto de cero pausa el dossier. el script usa el mecanismo oficial de autenticación de ese proveedor. para conectar Copilot, Grok u otro servicio, necesitas una CLI o API compatible con tu cuenta y un adaptador de este formato. una suscripción de chat y una clave API pueden tener cuotas y facturación distintas.

## ejecución y medición

el reparto tiene en cuenta el volumen ya asignado y la presión de cuota disponible. los niveles básico y estándar usan modelos de esos dos niveles. las tareas independientes pueden correr a la vez, con una tarea por proveedor en cada ronda. si falla por cuota, tiempo de espera, desconexión o capacidad técnica declarada, la tarea pasa al siguiente suplente aprobado en el dossier. el dossier muestra el orden y la estimación incluyendo los intentos adicionales. si se agotan los suplentes o se encuentra una restricción de seguridad, se guardan los resultados y se pausa la siguiente ronda. vuelve a autorizar el mismo dossier para reintentar las pendientes con los modelos ya aprobados.

Codex informa ventanas de cuota cuando App Server las devuelve. para Claude y Antigravity puedes guardar una lectura manual vigente en el proveedor con quota_snapshot, recorded_at, valid_until_epoch y windows (lista de objetos con used_percent). cuando el proveedor no entrega cuota se muestra sin datos. usage guarda las métricas que devuelve cada ejecución, si están disponibles. el rango previo es orientativo y excluye el turno de planificación de Claude Desktop. el reparto reduce la carga de una cuenta individual. el contexto adicional puede subir el total de tokens.

los trabajadores de esta versión entregan texto, análisis y propuestas de cambios. los resultados y los dossiers se guardan en el Mac y los prompts se envían al proveedor asignado.

## desarrollo

```sh
python3 server.py status
python3 server.py progress ID
python3 server.py approve ID
python3 -m unittest discover
zip -r ../irelevo.mcpb manifest.json icon.png LICENSE launch.sh server.py claude_team -x '*/__pycache__/*'
```

fuentes oficiales de [Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), [Codex App Server](https://learn.chatgpt.com/docs/app-server) y [Antigravity CLI](https://antigravity.google/docs/cli/headless/).

## comando /irelevo en Claude Desktop

instala o actualiza la extensión local `irelevo.mcpb`. después, sube `irelevo-plugin.zip` desde **Plugins → Agregar → Subir plugin**. la Skill añade el comando al menú que aparece al escribir `/` en Claude. selecciona **iRelevo** y envía el mensaje.

- `/irelevo` muestra el panel en el chat de Claude compatible con MCP Apps. si tu sesión de Code solo admite texto, devuelve ahí el mismo resumen de cuotas y planes.
- `/irelevo demo` genera un dossier con agentes simulados.
- `/irelevo prepara una guía de DNS con solo Codex` prepara un dossier real y espera la autorización. Claude propone herramientas de la sesión y, cuando puede buscar en la web, recomienda opciones externas con fuentes y requisitos. las herramientas externas se instalan por separado.

## comando /irelevo en Claude Code

si usas la pestaña **Code** de Claude Desktop o Claude Code en terminal, ejecuta
`./install-claude-code.sh` desde el repositorio. instala la Skill personal y registra el MCP
para todas tus carpetas de trabajo. si Code ya puede usar el conector iRelevo, ejecuta `./install-claude-code.sh --skill-only` para añadir únicamente el comando. abre una sesión nueva, selecciona una carpeta y escribe
`/irelevo`. el plugin de la sección anterior sirve para el chat normal de Claude.
la Skill también está en `.claude/skills` para quienes abran este repositorio.

## panel de iRelevo

pide en Claude «muestra iRelevo con team_panel» para el panel integrado. para el panel completo en el navegador, usa `team_panel_browser` o ejecuta `python3 server.py panel` desde el proyecto. la pantalla se sirve en el Mac y cada sesión tiene su propio enlace de acceso. en actividad, pulsa **Probar con simuladores** para crear tu primer dossier.

- **Cuentas** activa proveedores, elige modelos, añade adaptadores y consulta las cuotas disponibles. para iniciar sesión con un proveedor, copia su comando y ejecútalo en tu terminal.
- **Perfiles** incluye Ahorro, Equilibrado y Revisión a fondo. cada perfil guarda un presupuesto estimado por dossier, los proveedores que quieres usar y la reserva de cuota de Claude. la reserva aplica cuando se conoce la cuota y se comprueba al planificar. para usar otro perfil, nómbralo en tu mensaje a Claude o conviértelo en el predeterminado en el panel.
- **Actividad** se actualiza mientras el dossier está abierto. muestra asignaciones, dependencias, intentos, resultados y trabajo parcial si el adaptador lo facilita. puedes aprobar un presupuesto nuevo desde allí. los intentos se reservan antes de enviarlos y se contabilizan con consumo reportado o estimación cuando no hay lectura. el proveedor puede devolver un consumo superior al previsto.
- **Historial** agrupa duración, uso reportado y tus valoraciones desde el panel. el planificador usa el historial relevante para orientar futuras asignaciones.
- **Repositorios** indica explícitamente la carpeta raíz y los archivos que autorizas a compartir. iRelevo usa la versión confirmada en Git y prepara cambios de texto en ramas aisladas. el panel muestra el diff y permite ejecutar un comando de prueba de tu elección en esa rama. integra solo cuando confirmes y la rama principal siga limpia y en el punto de partida.

ejemplo de petición para un repositorio: «usa iRelevo con el perfil Equilibrado en /ruta/al/repositorio. comparte solo README.md y src/app.py. propón cambios en ambas partes y espera que apruebe el dossier».

los nuevos adaptadores también pueden devolver `{"status":"operational_unavailable","partial":"trabajo parcial opcional"}` para ceder el turno con el trabajo que ya hayan completado. `{"status":"policy_block"}` detiene el relevo de esa subtarea.


### lecturas de cuota

Codex consulta su App Server. para Claude y Antigravity puedes guardar manualmente el porcentaje usado y el reinicio de cada ventana desde el panel integrado. consulta las lecturas en **Ajustes → Uso** de Claude o en `/usage` de las CLI de Claude Code y Antigravity. iRelevo deja de mostrar una ventana cuando llega su reinicio.

Claude Code también puede proporcionar estas lecturas a iRelevo a través de su barra de estado. si ya tienes una barra personalizada, puedes añadir a su script un paso que pase el JSON oficial por stdin a `python3 /ruta/al/proyecto/server.py quota-capture`, sin sustituir el resto del script. iRelevo guarda únicamente la cuota y el momento de la lectura.

## Licencia
Código abierto con licencia [MIT](LICENSE).

## contacto

[Instagram](https://www.instagram.com/_shun._05/) · versión 0.4.0
