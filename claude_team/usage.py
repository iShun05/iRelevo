import math
import time
import json

from .product import write_json


WINDOWS = {"five_hour": ("5 horas", 300), "seven_day": ("Semanal", 10080)}
HINTS = {
    "claude": "Consulta Ajustes → Uso o /usage en Claude Code. iRelevo también admite las lecturas de la barra de estado de Claude Code.",
    "codex": "El servidor local de Codex no devolvió sus ventanas de cuota en esta consulta.",
    "antigravity": "Abre /usage en la interfaz de Antigravity y registra cada ventana que quieras consultar aquí.",
}


def record(root, provider, windows, source="lectura manual"):
    if provider not in ("claude", "antigravity"):
        raise ValueError("Esta entrada se usa para Claude o Antigravity.")
    if not 1 <= len(windows) <= 10:
        raise ValueError("Registra entre 1 y 10 ventanas de cuota.")
    now = time.time()
    valid = []
    for row in windows:
        percent = row["used_percent"]
        reset = row["resets_at_epoch"]
        bucket = row["bucket"].strip()
        if (not bucket or len(bucket) > 80 or type(percent) not in (int, float)
                or not math.isfinite(percent) or not 0 <= percent <= 100
                or type(reset) not in (int, float) or not math.isfinite(reset)
                or not now < reset < now + 90 * 86400):
            raise ValueError("Indica un nombre, porcentaje usado entre 0 y 100 y un reinicio futuro.")
        valid.append({"bucket": bucket, "used_percent": percent, "resets_at_epoch": reset})
    path = root / f"quota-{provider}.json"
    if source == "lectura manual" and path.exists():
        try:
            old = json.loads(path.read_text())
            labels = {window["bucket"] for window in valid}
            if old["quota_source"] == source:
                valid = [window for window in old["quota"]
                         if window["bucket"] not in labels and window["resets_at_epoch"] > now][-9:] + valid
        except (OSError, ValueError, KeyError, TypeError):
            pass
    snapshot = {"quota": valid, "quota_source": source, "quota_recorded_at_epoch": now}
    write_json(path, snapshot)
    return snapshot


def capture_claude(root, payload):
    windows = []
    now = time.time()
    for key, (label, _) in WINDOWS.items():
        window = payload.get("rate_limits", {}).get(key, {})
        used = window.get("used_percentage")
        reset = window.get("resets_at")
        if type(used) in (int, float) and type(reset) in (int, float) and 0 <= used <= 100 and reset > now:
            windows.append({"bucket": label, "used_percent": used, "resets_at_epoch": reset})
    if not windows:
        return None
    return record(root, "claude", windows, "barra de estado de Claude Code")


def annotate(root, row):
    if not row["enabled"]:
        return row
    provider = row["provider"]
    path = root / f"quota-{provider}.json"
    if not row.get("quota") and provider in {"claude", "antigravity"} and path.is_file():
        try:
            snapshot = json.loads(path.read_text())
            snapshot["quota"] = [window for window in snapshot["quota"] if window["resets_at_epoch"] > time.time()]
            if snapshot["quota"]:
                row.update(snapshot)
        except (OSError, ValueError, TypeError, KeyError):
            pass
    if not row.get("quota"):
        row["quota_hint"] = HINTS.get(provider, "El proveedor no devolvió una lectura de cuota.")
    return row
