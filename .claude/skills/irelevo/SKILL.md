---
name: irelevo
description: Invoca iRelevo con /irelevo para abrir el panel local, ejecutar una demo o preparar un dossier de reparto entre IAs con herramientas y autorización.
---

# iRelevo

usa las herramientas MCP de la extensión local iRelevo. localízalas por su nombre o descripción.

- cuando se invoque `/irelevo` sin una tarea, llama a `team_panel` para mostrar las cuotas y planes dentro de Claude. si el cliente devuelve texto, muestra ese resumen. abre el navegador con `team_panel_browser` únicamente cuando el usuario lo pida. no inicies trabajos. si la herramienta no está disponible, indica que hace falta instalar o habilitar la extensión iRelevo en Claude Desktop.
- con `/irelevo demo` o al pedir una prueba local, llama a `team_demo`, muestra el dossier y espera aprobación.
- con una tarea real, revisa los MCP, conectores, plugins, Skills y herramientas que Claude expone en la sesión. incluye solo las relevantes. marca una herramienta como disponible únicamente cuando puedas confirmar su presencia. indica si la usaría Claude o si debe estar accesible para otro agente. la disponibilidad en Claude no implica que un proveedor externo pueda usarla.
- si falta una capacidad importante, y la sesión permite buscar en la web, usa búsquedas genéricas sin nombres de proyectos privados, archivos ni secretos. comprueba fuentes oficiales o el repositorio original. recomienda solo herramientas que aporten una mejora concreta e indica el requisito o coste si está verificado, junto con el enlace HTTPS. si la búsqueda no está disponible o no hay una opción pertinente, dilo. no instales ni invoques estas herramientas para ejecutar la tarea sin autorización.
- con una tarea tras `/irelevo`, llama primero a `team_plan` con el objetivo, las subtareas y sus dependencias. respeta los proveedores, perfil y presupuesto que indique el usuario. pasa las herramientas en `tooling` con `name`, `purpose`, `status` (`available` o `recommended`), `source`, `requirements` y `url` cuando proceda. si interviene un repositorio, incluye solo los archivos que el usuario autorice expresamente.
- muestra qué proveedor y modelo se asignaron, las dependencias, los suplentes, el presupuesto y las herramientas propuestas. distingue las que ya puede usar de las que requerirían instalación o acceso. indica cómo consultar el avance y espera a que el usuario apruebe el dossier. una invocación de la Skill solo solicita preparar el plan.
- tras una confirmación explícita del usuario, llama a `team_approve` para abrir la autorización del Mac o permite que el usuario autorice desde el panel. consulta el estado real con `team_progress`. si falla el planificador, informa del motivo y mantén el trabajo pendiente.
