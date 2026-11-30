# Historial de iRelevo

## 0.4.0 — 2026-11-30

**Cambiado**

- **Nombre.** La herramienta pasa a llamarse **iRelevo**: extensión, paneles, comando `/irelevo` y MCP `irelevo`. Los datos siguen en `~/Library/Application Support/Claude Team`. La extensión antigua «inexo» se puede desinstalar.

**Añadido**

- Código abierto con licencia MIT, logo e imagen de ejemplo.

**Archivos y pruebas**

- Todo el proyecto. macOS: pruebas automáticas y panel local capturado con la demo. Sin probar dentro de Claude Desktop.

## 0.3.5 — 2026-11-30

**Cambiado**

- **Logo nuevo.** Familia «Pliegue» en matriz de puntos, en el icono de la extensión y en ambos paneles.

**Archivos y pruebas**

- `icon.png`, `claude_team/`, `assets/logo.svg`. macOS: pruebas automáticas. Sin probar dentro de Claude Desktop.

## 0.3.4 — 2026-11-30

**Cambiado**

- **Diseño iNexo en los dos paneles.** Superficie negra sobre un marco oscuro, relleno en lugar de cajas, radios redondeados y un solo acento verde. El panel integrado conserva el tema claro y oscuro de Claude. El resaltado se retira en 100 ms y se desactiva si el sistema pide menos movimiento.

**Archivos y pruebas**

- `claude_team/embedded_panel.html`, `claude_team/panel_assets/style.css`. macOS: pruebas automáticas y revisión de ambos paneles en navegador (el integrado, con datos de ejemplo). Sin probar dentro de Claude Desktop.

## 0.3.3 — 2026-11-30

**Añadido**

- Logo de la app inexo en el panel local, el panel integrado y el icono de la extensión.
- Versión visible y contacto de Instagram en ambos paneles.

**Archivos y pruebas**

- `claude_team/`, `manifest.json`, `icon.png`. macOS: 5 pruebas correctas y panel local revisado en navegador. Panel integrado y extensión instalada sin probar.
