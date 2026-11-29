import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading


NAMES = ("claude", "codex", "antigravity")
BINARIES = dict(zip(NAMES, ("claude", "codex", "agy")))
LEVELS = ("basic", "standard", "critical")
DEFAULTS = {
    "claude": {"basic": "haiku", "standard": "sonnet", "critical": "opus"},
    "codex": {},
    "antigravity": {},
}


def executable(name):
    binary = BINARIES[name]
    for path in (shutil.which(binary), Path.home() / ".local/bin" / binary,
                 Path("/opt/homebrew/bin") / binary, Path("/usr/local/bin") / binary,
                 Path("/Applications/ChatGPT Codex.app/Contents/Resources") / binary):
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return str(path)
    raise RuntimeError(f"No se encuentra el ejecutable {binary}.")


def run(argv, payload=None, timeout=15):
    with tempfile.TemporaryDirectory(prefix="claude-team-") as folder:
        proc = subprocess.Popen(
            argv, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(payload, timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.communicate()
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise RuntimeError("El proveedor superó el tiempo de espera.") from exc
        return proc.returncode, stdout, stderr


def check_process(code, stdout, stderr):
    if code:
        combined = (stdout + "\n" + stderr).lower()
        for patterns, message in (
            (("rate limit", "quota", "usage limit", "resource_exhausted"), "cuota o límite alcanzado"),
            (("not logged", "not authenticated", "login required", "unauthenticated"), "sesión sin autenticar"),
            (("model not found", "unsupported model", "does not exist"), "modelo no disponible"),
            (("operation not permitted", "permission denied"), "permisos insuficientes en este entorno"),
        ):
            if any(pattern in combined for pattern in patterns):
                raise RuntimeError(f"El proveedor devolvió un error: {message}.")
        raise RuntimeError(f"El proveedor terminó con código {code}. Revisa su CLI.")


def codex_catalog(binary):
    with tempfile.TemporaryDirectory(prefix="claude-team-status-") as folder:
        with subprocess.Popen(
            [binary, "app-server"], cwd=folder, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        ) as proc:
            messages = queue.Queue()

            def receive():
                for line in proc.stdout:
                    try:
                        messages.put(json.loads(line))
                    except json.JSONDecodeError:
                        continue
                messages.put(None)

            reader = threading.Thread(target=receive, daemon=True)
            reader.start()

            def send(method, params, identifier=None):
                request = {"method": method, "params": params}
                if identifier is not None:
                    request["id"] = identifier
                proc.stdin.write(json.dumps(request) + "\n")
                proc.stdin.flush()

            try:
                send("initialize", {"clientInfo": {"name": "claude-team", "version": "0.1.0"},
                                    "capabilities": {"experimentalApi": True}}, 0)
                result = {}
                methods = {1: "account", 2: "models", 3: "limits"}
                while len(result) < len(methods):
                    message = messages.get(timeout=8)
                    if message is None:
                        break
                    identifier = message.get("id")
                    if identifier == 0:
                        if "error" in message:
                            break
                        send("initialized", {})
                        send("account/read", {"refreshToken": False}, 1)
                        send("model/list", {"limit": 100}, 2)
                        send("account/rateLimits/read", {}, 3)
                    elif identifier in methods:
                        result[methods[identifier]] = message.get("result")
                return result
            except queue.Empty:
                return result
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                reader.join(timeout=2)


def codex_models(catalog):
    entries = (catalog or {}).get("data", [])
    models = [entry.get("model") or entry.get("id") for entry in entries
              if not entry.get("hidden")]
    models = [model for model in models if isinstance(model, str)]
    preferences = {
        "basic": ("luna", "mini", "spark"),
        "standard": ("sol", "terra"),
        "critical": ("astra",),
    }
    chosen = {}
    for level, names in preferences.items():
        for name in names:
            match = next((model for model in models if name in model.lower()), None)
            if match:
                chosen[level] = match
                break
    if "standard" not in chosen:
        defaults = [entry.get("model") or entry.get("id") for entry in entries
                    if entry.get("isDefault") and not entry.get("hidden")]
        chosen["standard"] = next((model for model in defaults
                                   if model and not re.search(r"astra|fable|opus|pro|max", model, re.I)), None)
    return {level: model for level, model in chosen.items() if model}


def quota_windows(limits):
    if not limits:
        return []
    now = dt.datetime.now(dt.timezone.utc).timestamp()
    buckets = limits.get("rateLimitsByLimitId") or {
        "codex": limits.get("rateLimits") or {}
    }
    return [
        {"bucket": name, "used_percent": window["usedPercent"],
         "window_minutes": window.get("windowDurationMins"), "resets_at_epoch": window.get("resetsAt")}
        for name, bucket in buckets.items()
        for window in (bucket.get("primary"), bucket.get("secondary"))
        if window and isinstance(window.get("usedPercent"), (int, float))
        and (not window.get("resetsAt") or window["resetsAt"] > now)
    ]


def inspect(name, settings):
    info = {"provider": name, "enabled": settings.get("enabled", True), "available": False,
            "models": {}, "quota": [], "quota_source": "sin datos", "status": ""}
    try:
        binary = executable(name)
        models = DEFAULTS[name].copy()
        if name == "claude":
            _, stdout, _ = run([binary, "auth", "status", "--json"])
            if not json.loads(stdout).get("loggedIn"):
                raise RuntimeError("Claude Code requiere iniciar sesión.")
            info["auth"] = "Claude Code"
        elif name == "codex":
            code, _, _ = run([binary, "login", "status"])
            if code:
                raise RuntimeError("Codex CLI requiere iniciar sesión.")
            info["auth"] = "sesión local de Codex"
            try:
                catalog = codex_catalog(binary)
                models.update(codex_models(catalog.get("models")))
                info["quota"] = quota_windows(catalog.get("limits"))
                if info["quota"]:
                    info["quota_source"] = "Codex App Server"
            except (OSError, ValueError, RuntimeError):
                pass
        else:
            # El comando de metadatos evita generar una respuesta de un modelo.
            code, stdout, stderr = run([binary, "models"], timeout=12)
            check_process(code, stdout, stderr)
            info["catalog"] = stdout.strip()[:4000]
            info["auth"] = "CLI de Antigravity"
        models.update(settings.get("models", {}))
        info.update(models={key: value for key, value in models.items() if value},
                    available=True, status="disponible")
        if not info["models"]:
            info["status"] = "sin modelo configurado"
        if info["quota_source"] == "sin datos":
            snapshot = settings.get("quota_snapshot")
            if snapshot and snapshot.get("valid_until_epoch", 0) > dt.datetime.now(dt.timezone.utc).timestamp():
                info.update(quota=snapshot["windows"], quota_source="lectura manual vigente",
                            quota_recorded_at=snapshot["recorded_at"])
    except (OSError, ValueError, RuntimeError) as exc:
        info["status"] = str(exc)
    return info


def execute(name, model, prompt, timeout):
    binary = executable(name)
    if name == "claude":
        argv = [binary, "--setting-sources", "", "--print", "--output-format", "json", "--model", model,
                "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--no-session-persistence"]
        code, stdout, stderr = run(argv, prompt, timeout)
        check_process(code, stdout, stderr)
        response = json.loads(stdout)
        if response.get("is_error") or response.get("subtype") != "success":
            raise RuntimeError("Claude Code no completó la tarea.")
        answer = response.get("result")
        usage = response.get("usage")
    elif name == "codex":
        argv = [binary, "-a", "never", "exec", "--json", "--ephemeral", "--sandbox", "read-only",
                "--skip-git-repo-check", "--model", model, "-"]
        code, stdout, stderr = run(argv, prompt, timeout)
        check_process(code, stdout, stderr)
        events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        completed = next((event for event in reversed(events) if event.get("type") == "turn.completed"), None)
        if completed is None or any(event.get("type") == "turn.failed" for event in events):
            raise RuntimeError("Codex no cerró el turno correctamente.")
        answer = "\n\n".join(event["item"]["text"] for event in events
                              if event.get("type") == "item.completed"
                              and event.get("item", {}).get("type") == "agent_message")
        usage = completed.get("usage")
    else:
        argv = [binary, "--print", "--input-format", "text", "--output-format", "json",
                "--mode", "plan", "--sandbox", "--disable-slash-commands", "--model", model]
        code, stdout, stderr = run(argv, prompt, timeout)
        check_process(code, stdout, stderr)
        response = json.loads(stdout)
        if response.get("status") != "SUCCESS":
            raise RuntimeError("Antigravity no completó la tarea.")
        answer = response.get("response")
        usage = response.get("usage") or response.get("stats")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("El proveedor no entregó un resultado de texto.")
    return answer, usage


def inspect_adapter(name, settings):
    if name in NAMES:
        return inspect(name, settings)
    command = settings.get("command", [])
    available = bool(command and shutil.which(command[0]))
    return {"provider": name, "enabled": settings.get("enabled", True),
            "available": available, "models": settings.get("models", {}),
            "quota": [], "quota_source": "sin datos",
            "status": "disponible" if available else "adaptador no encontrado"}


def execute_adapter(name, settings, model, prompt, timeout):
    if name in NAMES:
        return execute(name, model, prompt, timeout)
    code, stdout, stderr = run(settings["command"], json.dumps({"model": model, "prompt": prompt}), timeout)
    check_process(code, stdout, stderr)
    result = json.loads(stdout)
    if not isinstance(result.get("answer"), str) or not result["answer"].strip():
        raise RuntimeError("El adaptador no devolvió una respuesta de texto.")
    return result["answer"], result.get("usage")
