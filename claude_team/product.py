import json
import os
import tempfile
from collections import defaultdict
from pathlib import Path


PROFILES = {
    "ahorro": {"label": "Ahorro", "reserve_claude": 35, "max_tokens": 12000, "review": False, "economy": True},
    "equilibrado": {"label": "Equilibrado", "reserve_claude": 20, "max_tokens": 35000, "review": False},
    "revision": {"label": "Revisión a fondo", "reserve_claude": 10, "max_tokens": 80000, "review": True},
}


def write_json(path, value):
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(value, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def preferences(root):
    path = root / "preferences.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    return {"default": data.get("default", "equilibrado"),
            "profiles": {**PROFILES, **data.get("profiles", {})}}


def dossiers(root, limit=250):
    paths = []
    for path in root.glob("*.json"):
        if len(path.stem) == 36 and path.is_file():
            try:
                paths.append((path.stat().st_mtime, path))
            except FileNotFoundError:
                continue
    for _, path in sorted(paths, reverse=True)[:limit]:
        try:
            yield json.loads(path.read_text())
        except (ValueError, OSError):
            continue


def tokens(usage):
    if not isinstance(usage, dict):
        return None
    if isinstance(usage.get("total_tokens"), int):
        return usage["total_tokens"]
    keys = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    fields = [usage[key] for key in keys if isinstance(usage.get(key), int)]
    return sum(fields) if fields else None


def history(root, project=None):
    rows = defaultdict(lambda: {"runs": 0, "accepted": 0, "returned": 0, "usage_n": 0,
                                "tokens": 0, "seconds": 0, "timed": 0})
    for plan in dossiers(root):
        if plan.get("demonstration") or (project is not None and (plan.get("project") or {}).get("path") != project):
            continue
        for task in plan.get("tasks", []):
            if not task.get("finished_at"):
                continue
            row = rows[(task["provider"], task["model"], task["level"])]
            row["runs"] += 1
            row["accepted"] += int(task.get("feedback") == "accepted")
            row["returned"] += int(task.get("feedback") == "returned")
            measured = tokens(task.get("usage"))
            if measured is not None:
                row["usage_n"] += 1
                row["tokens"] += measured
            if task.get("seconds") is not None:
                row["seconds"] += task["seconds"]
                row["timed"] += 1
    return rows


def history_score(row):
    if not row:
        return 0
    reviews = row["accepted"] + row["returned"]
    quality = 8 * (row["returned"] - row["accepted"]) / (reviews + 3)
    usage = 0
    if row["usage_n"]:
        usage = min(12, row["tokens"] / row["usage_n"] / 400)
    return quality + usage


def budget_charge(plan):
    return sum(attempt.get("charge", 0) for task in plan["tasks"] for attempt in task.get("attempts", []))
