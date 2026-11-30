import fcntl
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from urllib.parse import urlsplit

from . import product, providers, repository


ASSETS = Path(__file__).with_name("panel_assets")
FILES = {"/": ("index.html", "text/html; charset=utf-8"),
         "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         "/logo.png": ("logo.png", "image/png")}


def settings_changes(team, value):
    prefs = product.preferences(team.ROOT)
    config = team.configuration()
    for name, edits in value.get("providers", {}).items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", name):
            raise ValueError("Identificador de proveedor inválido.")
        settings = config.get(name, {})
        models = {tier: model.strip() for tier, model in edits.get("models", {}).items() if model.strip()}
        providers.configured_models({"models": models})
        if name not in config and name not in providers.NAMES:
            settings = {"command": edits["command"]}
            providers.adapter_command(settings)
        config[name] = {**settings, "enabled": bool(edits.get("enabled", True)), "models": models}
    profile = value.get("profile")
    if profile:
        key = profile["key"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,35}", key):
            raise ValueError("Identificador de perfil inválido.")
        cap, reserve = profile["max_tokens"], profile["reserve_claude"]
        if type(cap) is not int or not 1 <= cap <= 10_000_000 or type(reserve) is not int or not 0 <= reserve <= 100:
            raise ValueError("Revisa los límites del perfil.")
        selected = profile["providers"]
        if not isinstance(selected, list) or any(name not in config for name in selected):
            raise ValueError("Selecciona proveedores configurados.")
        prefs["profiles"][key] = {"label": profile["label"].strip()[:45] or key,
                                  "max_tokens": cap, "reserve_claude": reserve, "providers": selected,
                                  "review": bool(profile.get("review")), "economy": bool(profile.get("economy"))}
    if value.get("default"):
        if value["default"] not in prefs["profiles"]:
            raise ValueError("Perfil predeterminado desconocido.")
        prefs["default"] = value["default"]
    if value.get("providers"):
        product.write_json(team.CONFIG, config)
    if profile or value.get("default"):
        product.write_json(team.ROOT / "preferences.json", prefs)
    return {"saved": True}


def overview(team):
    current = list(product.dossiers(team.ROOT, 60))
    return {
        "settings": {name: {"enabled": settings.get("enabled", True), "models": settings.get("models", {})}
                     for name, settings in team.configuration().items()},
        "preferences": product.preferences(team.ROOT),
        "plans": [{key: team.public(plan).get(key) for key in
                   ("id", "goal", "status", "profile", "max_tokens", "charged_tokens", "created_at", "demonstration")}
                  for plan in current],
        "history": [dict(row, provider=provider, model=model, level=level)
                    for (provider, model, level), row in sorted(product.history(team.ROOT).items())],
    }


def mutate(team, path, payload):
    if path == "/api/settings":
        return settings_changes(team, payload)
    if path == "/api/demo":
        return team.make_demo()
    if path == "/api/plan":
        return team.make_plan(**payload)
    identifier = payload["id"]
    if path == "/api/approve":
        return team.authorize(identifier, payload.get("max_tokens"))
    plan = team.load(identifier)
    if plan["status"] not in {"paused", "done"}:
        raise ValueError("Espera a que termine la ronda.")
    with open(team.path_for(identifier).with_suffix(".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan = team.load(identifier)
        if path == "/api/feedback":
            selection = payload["feedback"]
            if selection not in {"accepted", "returned"}:
                raise ValueError("Valoración inválida.")
            task = next(task for task in plan["tasks"] if task["id"] == payload["task"])
            if task["status"] != "done" or plan.get("demonstration"):
                raise ValueError("Valora una subtarea real que haya terminado.")
            task["feedback"] = selection
        elif path == "/api/verify":
            task = next(task for task in plan["tasks"] if task["id"] == payload["task"])
            code = task.get("repository_result", {})
            if not code.get("commit"):
                raise ValueError("La subtarea no tiene un commit que verificar.")
            code.setdefault("tests", []).append(repository.verify(plan["project"], identifier,
                                                                 task["id"], payload["argv"]))
        elif path == "/api/integrate":
            if plan["status"] != "done" or not plan.get("project") or plan.get("integrated"):
                raise ValueError("Este dossier no está listo para integrar.")
            commits = list(dict.fromkeys(commit for task in plan["tasks"] for commit in
                                         task.get("repository_result", {}).get("commits", [])))
            if not commits:
                raise ValueError("El dossier no contiene commits.")
            plan["integrated"] = repository.integrate(plan["project"], commits)
        else:
            raise ValueError("Acción desconocida.")
        team.save(plan)
    return team.public(plan)


def handler(team, token):
    class PanelHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def reply(self, code, data, mime="application/json; charset=utf-8"):
            body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def dispatch(self, write=False):
            self.connection.settimeout(8)
            host = f"127.0.0.1:{self.server.server_port}"
            path = urlsplit(self.path).path
            if self.headers.get("Host") != host:
                self.reply(403, {"error": "Origen no permitido."})
                return
            if path in FILES and not write:
                name, mime = FILES[path]
                self.reply(200, (ASSETS / name).read_bytes(), mime)
                return
            auth = self.headers.get("Authorization", "")
            if not secrets.compare_digest(auth, "Bearer " + token) or (
                    write and self.headers.get("Origin") != "http://" + host):
                self.reply(403, {"error": "Vuelve a abrir el panel desde iRelevo."})
                return
            self.server.last_use = time.monotonic()
            try:
                if write:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length < 350_000:
                        raise ValueError("Tamaño de solicitud inválido.")
                    payload = json.loads(self.rfile.read(length))
                    with self.server.mutation:
                        result = mutate(team, path, payload)
                elif path == "/api/overview":
                    result = overview(team)
                elif path == "/api/status":
                    result = team.statuses(team.configuration())
                elif path.startswith("/api/plan/"):
                    result = team.public(team.load(path.rsplit("/", 1)[1]))
                else:
                    self.reply(404, {"error": "Página no encontrada."})
                    return
                self.reply(200, result)
            except (ValueError, OSError, RuntimeError, KeyError, StopIteration, TypeError) as exc:
                self.reply(400, {"error": str(exc) or "No se pudo completar la acción."})

        def do_GET(self):
            self.dispatch()

        def do_POST(self):
            self.dispatch(write=True)

    return PanelHandler


def serve():
    import threading
    import webbrowser
    from . import main as team

    token = secrets.token_urlsafe(32)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(team, token)) as server:
        server.mutation = threading.Lock()
        server.last_use = time.monotonic()
        server.timeout = 1
        url = f"http://127.0.0.1:{server.server_port}/#{token}"
        print(url, flush=True)
        webbrowser.open(url)
        while time.monotonic() - server.last_use < 1800:
            server.handle_request()


def launch():
    subprocess.Popen([sys.executable, "-m", "claude_team.main", "panel"],
                     cwd=Path(__file__).resolve().parents[1], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"status": "opening", "message": "Se ha solicitado abrir el panel local en el navegador."}
