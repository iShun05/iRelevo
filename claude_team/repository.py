import json
from pathlib import Path
import subprocess


def git(folder, *args, stdin=None, check=True):
    result = subprocess.run(["/usr/bin/git", "-c", "core.hooksPath=/dev/null",
                             "-c", "commit.gpgsign=false", "-C", str(folder), *args],
                            input=stdin, capture_output=True, text=True, timeout=45)
    if check and result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip()[:700])
    return result.stdout.strip() if check else result


def prepare(root, folder, files):
    folder = str(Path(folder).expanduser().resolve(strict=True))
    if folder != git(folder, "rev-parse", "--show-toplevel"):
        raise ValueError("Indica la carpeta raíz del repositorio.")
    allowed = set()
    for name in files:
        path = Path(name)
        if (path.is_absolute() or ".." in path.parts or name != path.as_posix()
                or not path.parts or any(part.casefold() == ".git" for part in path.parts)
                or any(ord(char) < 32 for char in name)):
            raise ValueError("Usa rutas de archivos relativas a la raíz del proyecto.")
        allowed.add(name)
    if not allowed or len(allowed) > 16:
        raise ValueError("Selecciona entre 1 y 16 archivos de texto.")
    base = git(folder, "rev-parse", "HEAD")
    branch = git(folder, "symbolic-ref", "--short", "HEAD")
    snapshot = {}
    size = 0
    for name in sorted(allowed):
        op = git(folder, "ls-tree", base, "--", f":(literal){name}")
        if op and not op.startswith(("100644 blob ", "100755 blob ")):
            raise ValueError(f"Tipo de archivo no admitido: {name}.")
        for parent in Path(name).parents:
            if str(parent) == ".":
                continue
            entry = git(folder, "ls-tree", base, "--", f":(literal){parent.as_posix()}")
            if entry and not entry.startswith("040000 tree "):
                raise ValueError(f"La ruta no está dentro de una carpeta normal: {name}.")
        if op and int(git(folder, "cat-file", "-s", f"{base}:{name}")) > 40000:
            raise ValueError(f"El archivo es demasiado grande: {name}.")
        result = git(folder, "cat-file", "-p", f"{base}:{name}", check=False) if op else None
        content = result.stdout if result is not None and result.returncode == 0 else None
        size += len(content or "")
        if size > 65000 or "\x00" in (content or ""):
            raise ValueError("El contexto debe ser texto y ocupar menos de 65.000 caracteres.")
        snapshot[name] = content
    return {"path": folder, "base": base, "branch": branch, "files": snapshot,
            "worktrees": str(root / "worktrees")}


def context(project, dependencies):
    files = project["files"].copy()
    for predecessor in dependencies:
        files.update(predecessor.get("repository_result", {}).get("context_changes", {}))
    return files


def stage(project, identifier, task, files, response, dependencies):
    body = response.strip()
    if body.startswith("```") and body.endswith("```"):
        body = body.split("\n", 1)[1].rsplit("```", 1)[0]
    result = json.loads(body)
    changes = result["changes"]
    if not isinstance(changes, dict) or set(changes) - set(files):
        raise ValueError("La respuesta contiene archivos fuera del dossier aprobado.")
    if any(not isinstance(content, str) or "\x00" in content or len(content) > 80000 for content in changes.values()):
        raise ValueError("El resultado contiene un archivo que excede el límite o no es texto.")
    inherited = {}
    for dependency in dependencies:
        inherited.update(dependency.get("repository_result", {}).get("context_changes", {}))
    sources = list(dict.fromkeys(commit for dep in dependencies
                                 for commit in dep.get("repository_result", {}).get("commits", [])))
    if not changes:
        return str(result.get("summary", "")), {"changes": {}, "context_changes": inherited, "checks": [],
                                                 "commits": sources}
    folder = Path(project["worktrees"]) / identifier / task
    branch = f"iagentrelay/{identifier}/{task}"
    if folder.exists():
        raise RuntimeError("Ya existe la rama de esta subtarea. Puedes inspeccionarla desde el panel.")
    folder.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    git(project["path"], "worktree", "add", "-b", branch, str(folder), project["base"])
    try:
        for commit in sources:
            git(folder, "-c", "user.name=iAgentRelay", "-c", "user.email=iagentrelay@localhost", "cherry-pick", commit)
        for name, content in changes.items():
            target = folder / name
            if not target.resolve().is_relative_to(folder.resolve()):
                raise RuntimeError(f"Ruta fuera de la rama aislada: {name}.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        git(folder, "add", "--", *(f":(literal){name}" for name in changes))
        git(folder, "diff", "--cached", "--check")
        diff = git(folder, "diff", "--cached", "--no-ext-diff", "--no-textconv")
        if not diff:
            return str(result.get("summary", "")), {"changes": {}, "context_changes": inherited, "checks": ["git diff --cached --check"], "branch": branch, "commits": sources}
        git(folder, "-c", "user.name=iAgentRelay", "-c", "user.email=iagentrelay@localhost",
            "commit", "-m", f"iAgentRelay: {task}")
        commit = git(folder, "rev-parse", "HEAD")
    except Exception:
        git(project["path"], "worktree", "remove", "--force", str(folder), check=False)
        git(project["path"], "branch", "-D", branch, check=False)
        raise
    return str(result.get("summary", "")), {"changes": changes, "context_changes": {**inherited, **changes}, "diff": diff, "checks": ["git diff --cached --check"],
                                             "branch": branch, "commit": commit, "commits": [*sources, commit]}


def integrate(project, commits):
    folder = project["path"]
    if git(folder, "symbolic-ref", "--short", "HEAD") != project["branch"]:
        raise RuntimeError("Abre la rama base antes de integrar.")
    if git(folder, "status", "--porcelain") or git(folder, "rev-parse", "HEAD") != project["base"]:
        raise RuntimeError("La rama base cambió o tiene archivos pendientes. Revisa las ramas por separado.")
    result = git(folder, "cherry-pick", *commits, check=False)
    if result.returncode:
        git(folder, "cherry-pick", "--abort", check=False)
        raise RuntimeError("No se pudieron integrar los cambios. " + result.stderr.strip()[:500])
    return git(folder, "rev-parse", "HEAD")


def verify(project, identifier, task, argv):
    if (not isinstance(argv, list) or not 1 <= len(argv) <= 30
            or not all(isinstance(arg, str) and 0 < len(arg) <= 2000 and "\x00" not in arg for arg in argv)):
        raise ValueError("Indica el comando como una lista JSON de argumentos.")
    folder = Path(project["worktrees"]) / identifier / task
    if not folder.is_dir():
        raise ValueError("No hay una rama aislada para esta subtarea.")
    try:
        result = subprocess.run(argv, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        return {"command": argv, "exit_code": None, "output": "La prueba superó los 120 segundos."}
    return {"command": argv, "exit_code": result.returncode, "output": result.stdout[-16000:]}
