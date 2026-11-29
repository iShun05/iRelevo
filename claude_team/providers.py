import datetime as dt
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time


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
            (("not logged", "not authenticated", "login required", "unauthenticated",
              "authentication required", "not signed in"), "sesión sin autenticar"),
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
                result = {}
                deadline = time.monotonic() + 8
                send("initialize", {"clientInfo": {"name": "claude-team", "title": "iAgentRelay",
                                                   "version": "0.2.1"},
                                    "capabilities": {"experimentalApi": True}}, 0)
                methods = {1: "account", 2: "models", 3: "limits"}
                while len(result) < len(methods):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    message = messages.get(timeout=remaining)
                    if message is None:
                        break
                    identifier = message.get("id")
                    if identifier == 0:
                        if "error" in message:
                            break
                        proc.stdin.write('{"method":"initialized"}\n')
                        proc.stdin.flush()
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


def codex_cached_catalog():
    cache = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "models_cache.json"
    try:
        data = json.loads(cache.read_text())
        fetched_at = dt.datetime.fromisoformat(data["fetched_at"].replace("Z", "+00:00"))
        age = dt.datetime.now(dt.timezone.utc) - fetched_at
        if not dt.timedelta(minutes=-5) <= age <= dt.timedelta(days=7):
            return None, None
        entries = [
            {"model": model["slug"], "isDefault": position == 0}
            for position, model in enumerate(sorted(data["models"], key=lambda model: model["priority"]))
            if model.get("visibility") == "list" and isinstance(model.get("slug"), str)
        ]
        return {"data": entries}, fetched_at.isoformat()
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def antigravity_models(output):
    # `agy models` prints a slug followed by the display name.
    slugs = re.findall(r"^[ \t]*([a-z0-9][a-z0-9_-]*-[a-z0-9_-]+)[ \t]+\S",
                       output, re.MULTILINE)
    hydrogen = [slug for slug in slugs if "-hydrogen" in slug]
    flash = [slug for slug in slugs if "-flash" in slug]
    general = hydrogen or flash
    if not general:
        return {}
    return {
        "basic": next((slug for slug in general if slug.endswith("-low")), general[0]),
        "standard": next((slug for slug in general if slug.endswith("-medium")), general[0]),
    }


def configured_models(settings):
    models = settings.get("models", {})
    if not isinstance(models, dict) or any(
        tier not in LEVELS or (model is not None and
                               (not isinstance(model, str) or not model.strip() or model.startswith("-")))
        for tier, model in models.items()
    ):
        raise ValueError("Los modelos deben usar niveles válidos y contener identificadores de texto.")
    return models


def apply_quota_snapshot(info, settings):
    snapshot = settings.get("quota_snapshot")
    if info["quota"] or not isinstance(snapshot, dict):
        return
    deadline = snapshot.get("valid_until_epoch")
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.time():
        return
    windows = snapshot.get("windows")
    if not isinstance(windows, list):
        return
    valid = [window for window in windows if isinstance(window, dict)
             and type(window.get("used_percent")) in (int, float)
             and 0 <= window["used_percent"] <= 100]
    if valid:
        info.update(quota=valid, quota_source="lectura manual vigente",
                    quota_recorded_at=snapshot.get("recorded_at"))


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
            code, stdout, stderr = run([binary, "auth", "status", "--json"])
            auth = json.loads(stdout) if stdout.strip() else {}
            if not auth.get("loggedIn"):
                if not auth and code:
                    check_process(code, stdout, stderr)
                raise RuntimeError("Claude Code requiere iniciar sesión con claude auth login.")
            info.update(auth="Claude Code", model_source="alias de Claude Code")
        elif name == "codex":
            code, _, _ = run([binary, "login", "status"])
            if code:
                raise RuntimeError("Codex CLI requiere iniciar sesión.")
            info["auth"] = "sesión local de Codex"
            try:
                catalog = codex_catalog(binary)
            except (OSError, ValueError, RuntimeError):
                catalog = {}
            models.update(codex_models(catalog.get("models")))
            info["quota"] = quota_windows(catalog.get("limits"))
            if info["quota"]:
                info["quota_source"] = "Codex App Server"
            if models:
                info["model_source"] = "Codex App Server"
            else:
                cached, fetched_at = codex_cached_catalog()
                models.update(codex_models(cached))
                if models:
                    info.update(model_source="caché local de Codex", model_recorded_at=fetched_at)
        else:
            # El comando de metadatos evita generar una respuesta de un modelo.
            code, stdout, stderr = run([binary, "models"], timeout=12)
            check_process(code, stdout, stderr)
            models.update(antigravity_models(stdout))
            if models:
                info["model_source"] = "agy models"
            info["auth"] = "CLI de Antigravity"
        configured = configured_models(settings)
        if configured:
            info["model_source"] = "configuración local" if not models else (
                info["model_source"] + " y configuración local"
            )
        models.update(configured)
        info.update(models={key: value for key, value in models.items() if value},
                    available=True, status="disponible")
        if not info["models"]:
            info["status"] = "sin modelo configurado"
        apply_quota_snapshot(info, settings)
    except (OSError, ValueError, RuntimeError) as exc:
        info["status"] = str(exc)
    return info


class ProviderInterrupted(RuntimeError):
    def __init__(self, message, partial):
        super().__init__(message)
        self.partial = partial


def execute(name, model, prompt, timeout):
    binary = executable(name)
    if name == "claude":
        argv = [binary, "--safe-mode", "--setting-sources", "", "--print", "--output-format", "json", "--model", model,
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
                "--ignore-user-config", "--disable", "shell_tool", "--disable", "apps",
                "--disable", "hooks", "--disable", "plugins", "--skip-git-repo-check", "--model", model, "-"]
        code, stdout, stderr = run(argv, prompt, timeout)
        events = []
        for line in stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        answer = "\n\n".join(event["item"]["text"] for event in events
                              if event.get("type") == "item.completed"
                              and event.get("item", {}).get("type") == "agent_message")
        try:
            check_process(code, stdout, stderr)
        except RuntimeError as exc:
            raise ProviderInterrupted(str(exc), answer) from exc
        completed = next((event for event in reversed(events) if event.get("type") == "turn.completed"), None)
        if completed is None or any(event.get("type") == "turn.failed" for event in events):
            raise ProviderInterrupted("Codex no cerró el turno correctamente.", answer)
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
    info = {"provider": name, "enabled": settings.get("enabled", True),
            "available": False, "models": {}, "quota": [], "quota_source": "sin datos"}
    try:
        adapter_command(settings)
        models = {tier: model for tier, model in configured_models(settings).items() if model}
        info.update(available=bool(models), models=models,
                    status="disponible" if models else "sin modelo configurado",
                    model_source="configuración local")
        apply_quota_snapshot(info, settings)
    except (OSError, ValueError) as exc:
        info["status"] = str(exc)
    return info


def adapter_command(settings):
    command = settings.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(arg, str) for arg in command):
        raise ValueError("El adaptador requiere command como una lista de argumentos.")
    binary = shutil.which(os.path.expanduser(command[0]))
    if not binary:
        raise ValueError("No se encuentra el ejecutable del adaptador.")
    return [str(Path(binary).resolve()), *command[1:]]


def execute_adapter(name, settings, model, prompt, timeout):
    if name in NAMES:
        return execute(name, model, prompt, timeout)
    code, stdout, stderr = run(adapter_command(settings), json.dumps({"model": model, "prompt": prompt}), timeout)
    check_process(code, stdout, stderr)
    result = json.loads(stdout)
    if result.get("status") == "operational_unavailable":
        partial = result.get("partial")
        raise ProviderInterrupted("operational_unavailable", partial if isinstance(partial, str) else "")
    if result.get("status") == "policy_block":
        raise RuntimeError("El proveedor indicó una restricción de seguridad.")
    if not isinstance(result.get("answer"), str) or not result["answer"].strip():
        raise RuntimeError("El adaptador no devolvió una respuesta de texto.")
    return result["answer"], result.get("usage")
