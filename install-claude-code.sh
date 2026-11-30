#!/bin/sh
set -eu

source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
user_dir=${INEXO_INSTALL_HOME:-"$HOME"}
skill_dir="$user_dir/.claude/skills/irelevo"
server_dir="$user_dir/.local/share/irelevo-claude-code"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != "--skill-only" ]; }; then
    echo "Uso: $0 [--skill-only]" >&2
    exit 2
fi

umask 077
mkdir -p "$skill_dir"
cp "$source_dir/.claude/skills/irelevo/SKILL.md" "$skill_dir/SKILL.md"

if [ "$#" -eq 1 ]; then
    echo "Skill instalada. Abre una sesión nueva de Code, elige una carpeta y escribe /irelevo."
    exit 0
fi

if ! command -v claude >/dev/null 2>&1; then
    echo "La Skill se ha copiado. Claude Code debe estar instalado para registrar el MCP." >&2
    exit 1
fi

mkdir -p "$server_dir"
cp "$source_dir/launch.sh" "$source_dir/server.py" "$server_dir/"
mkdir -p "$server_dir/claude_team/panel_assets"
cp "$source_dir/claude_team/"*.py "$source_dir/claude_team/embedded_panel.html" "$server_dir/claude_team/"
cp "$source_dir/claude_team/panel_assets/"* "$server_dir/claude_team/panel_assets/"

if claude mcp get irelevo >/dev/null 2>&1; then
    echo "Ya hay un MCP llamado irelevo. Su registro se conserva."
else
    cd "$server_dir"
    claude mcp add --scope user --transport stdio irelevo -- /bin/sh "$server_dir/launch.sh"
fi

echo "Abre una sesión nueva de Code, elige una carpeta y escribe /irelevo."
