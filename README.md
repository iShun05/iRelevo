# iAgentRelay

> Split the work. Keep it moving.

extensión local de Claude Desktop para preparar, aprobar, ejecutar y retomar un reparto de trabajo entre varias IAs.

## instalación

1. abre el archivo `iAgentRelay.mcpb` e instala la extensión en Claude Desktop. requiere macOS y Python 3.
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
zip -r claude-team.mcpb manifest.json launch.sh server.py claude_team -x '*/__pycache__/*'
```

fuentes oficiales de [Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), [Codex App Server](https://learn.chatgpt.com/docs/app-server) y [Antigravity CLI](https://antigravity.google/docs/cli/headless/).
