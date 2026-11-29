"""Render the same plan for Claude Desktop and the native approval dialog."""

from datetime import datetime
from html import escape
import re


PROVIDERS = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity"}
LEVELS = {"basic": "Básica", "standard": "Estándar", "critical": "Exigente"}
PLAN_STATES = {
    "awaiting_approval": "Pendiente de autorización",
    "approved": "Autorizado",
    "running": "En ejecución",
    "paused": "En pausa",
    "done": "Completado",
}
TASK_STATES = {"pending": "Pendiente", "running": "En curso",
               "failed": "Con error", "done": "Completada"}


def compact(value, limit=180):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def markdown(value, limit=180):
    text = escape(compact(value, limit), quote=False)
    return re.sub(r"([\\`*_\[\]|~])", r"\\\1", text)


def provider_name(identifier):
    return PROVIDERS.get(identifier, identifier)


def format_number(value):
    return f"{value:,}".replace(",", "\u202f")


def token_range(bounds):
    lower, upper = bounds
    return f"{format_number(lower)}–{format_number(upper)}"


def estimated_by_provider(tasks):
    totals = {}
    for task in tasks:
        provider = task["provider"]
        lower, upper = task["estimated_tokens"]
        previous_lower, previous_upper = totals.get(provider, (0, 0))
        totals[provider] = previous_lower + lower, previous_upper + upper
    return totals


def quota_description(status):
    windows = status.get("quota") or []
    if not windows:
        return "Sin lectura disponible" if status.get("available") else "—"
    descriptions = []
    for window in windows:
        if not isinstance(window.get("used_percent"), (float, int)):
            continue
        labels = []
        if window.get("bucket"):
            labels.append(str(window["bucket"]))
        if window.get("window_minutes"):
            minutes = window["window_minutes"]
            labels.append(f"{minutes // 60} h" if minutes % 60 == 0 else f"{minutes} min")
        labels.append(f"{window['used_percent']:g} % usado")
        if window.get("resets_at_epoch"):
            reset = datetime.fromtimestamp(window["resets_at_epoch"]).strftime("%d/%m %H:%M")
            labels.append(f"reinicio {reset}")
        descriptions.append(" · ".join(labels))
    return " / ".join(descriptions) or "Sin lectura disponible"


def execution_rounds(tasks):
    done = {task["id"] for task in tasks if task["status"] == "done"}
    remaining = [task for task in tasks if task["id"] not in done]
    rounds = []
    while remaining:
        selected = []
        providers = set()
        for task in remaining:
            if all(dep in done for dep in task["depends_on"]) and task["provider"] not in providers:
                selected.append(task["id"])
                providers.add(task["provider"])
                if len(selected) == 4:
                    break
        if not selected:
            break
        rounds.append(selected)
        done.update(selected)
        remaining = [task for task in remaining if task["id"] not in done]
    return rounds


def render_dossier(plan):
    tasks = plan["tasks"]
    totals = estimated_by_provider(tasks)
    estimated = token_range(plan["estimated_tokens"])
    state = PLAN_STATES.get(plan["status"], plan["status"])
    lines = [
        "## Dossier de ejecución",
        "",
        markdown(plan["goal"], 440),
        "",
        f"**{state}** · {len(tasks)} subtareas · {len(totals)} proveedores · **{estimated} tokens estimados**.",
        "",
        "### Reparto",
        "",
        "| Subtarea | Proveedor y modelo | Nivel | Depende de | Estado | Tokens est. |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    if plan.get("profile"):
        lines[5] += f" · perfil {markdown(plan['profile'])}."
    for task in tasks:
        task_name = markdown(task["id"])
        title = task.get("title") or task["prompt"]
        model = markdown(task["model"], 80)
        dependencies = ", ".join(markdown(dep) for dep in task["depends_on"]) or "—"
        worker = markdown(provider_name(task["provider"]), 48)
        level = LEVELS.get(task["level"], task["level"])
        state = TASK_STATES.get(task["status"], task["status"])
        lines.append(f"| **{task_name}** · {markdown(title, 110)} | {worker} · {model} | "
                     f"{level} | {dependencies} | {state} | {token_range(task['estimated_tokens'])} |")
    substitutes = [task for task in tasks if task.get("substitutes")]
    if substitutes:
        lines.extend(["", "### Suplentes autorizables", "",
                      "se usan en este orden si falla la capacidad técnica o se agota la cuota."])
        for task in substitutes:
            choices = [f"{markdown(provider_name(item['provider']))} · {markdown(item['model'])}"
                       for item in task["substitutes"]]
            lines.append(f"- **{markdown(task['id'])}** · {' → '.join(choices)}.")
        maximum = sum(task["estimated_tokens"][1] * (1 + len(task.get("substitutes", []))) for task in tasks)
        lines.append(f"- **estimación alta con todos los intentos** · {format_number(maximum)} tokens.")
    rounds = execution_rounds(tasks)
    if rounds:
        lines.extend(["", "### Orden previsto", ""])
        for index, group in enumerate(rounds, 1):
            label = " en paralelo" if len(group) > 1 else ""
            lines.append(f"{index}. {', '.join(markdown(name) for name in group)}{label}.")
    lines.extend(["", "### Cuota y consumo previsto", "",
                  "| Proveedor | Estado | Cuota actual | Tokens est. |",
                  "| --- | --- | --- | ---: |"])
    for status in plan.get("inventory", []):
        provider = status["provider"]
        quota = markdown(quota_description(status), 420)
        source = status.get("quota_source")
        if status.get("quota") and source:
            quota += f" · {markdown(source, 65)}"
        estimate = token_range(totals[provider]) if provider in totals else "—"
        lines.append(f"| {markdown(provider_name(provider))} | {markdown(status['status'])} | "
                     f"{quota} | {estimate} |")
    if plan.get("max_tokens"):
        lines.extend(["", f"**Presupuesto estimado.** {format_number(plan.get('charged_tokens', 0))} de "
                      f"{format_number(plan['max_tokens'])} tokens contabilizados."])
    if plan.get("project"):
        lines.extend(["", f"**Repositorio.** {markdown(plan['project']['path'])}",
                      "archivos autorizados · " + ", ".join(map(markdown, plan["project"]["files"]))])
    for note in plan.get("notes", []):
        lines.extend(["", markdown(note)])
    for status, heading in (("available", "Herramientas disponibles propuestas"),
                            ("recommended", "Herramientas que podrías añadir")):
        items = [tool for tool in plan.get("tooling", []) if tool["status"] == status]
        if not items:
            continue
        lines.extend(["", f"### {heading}", ""])
        for item in items:
            what = f"- **{markdown(item['name'])}** · {markdown(item['purpose'], 450)}"
            what += f" · {markdown(item['source'])}" if item.get("source") else ""
            what += f" · {markdown(item['requirements'], 350)}" if item.get("requirements") else ""
            what += f" · <{item['url']}>" if item.get("url") else ""
            lines.append(what)
    if plan.get("error"):
        lines.extend(["", f"**Motivo de la pausa.** {markdown(plan['error'], 300)}"])
    for task in tasks:
        for attempt in task.get("attempts", []):
            lines.append(f"- {markdown(task['id'])} · {markdown(provider_name(attempt['provider']))} · "
                         f"{markdown(attempt.get('error', 'Completado'))}.")
        if task.get("error"):
            lines.extend(["", f"**{markdown(task['id'])}.** {markdown(task['error'], 300)}"])
    lines.extend(["", markdown(plan.get("estimate_note", ""),
                               300), "", f"identificador del dossier · `{plan['id']}`"])
    return "\n".join(lines)


def approval_summary(plan):
    pending = [task for task in plan["tasks"] if task["status"] != "done"]
    pending = [dict(task, **task.get("original_assignment", {})) for task in pending]
    totals = estimated_by_provider(pending)
    lower = sum(bounds[0] for bounds in totals.values())
    upper = sum(bounds[1] for bounds in totals.values())
    lines = [
        compact(plan["goal"], 160),
        "",
        f"{len(pending)} subtareas pendientes · {token_range((lower, upper))} tokens estimados.",
        "",
    ]
    for name, bounds in totals.items():
        models = dict.fromkeys(compact(task["model"], 50) for task in pending if task["provider"] == name)
        lines.append(f"• {compact(provider_name(name), 36)} · {', '.join(models)} · {token_range(bounds)}")
    alternates = dict.fromkeys(f"{compact(provider_name(item['provider']), 36)} · {compact(item['model'], 48)}"
                               for task in pending for item in task.get("substitutes", []))
    if alternates:
        max_tokens = sum(task["estimated_tokens"][1] * (1 + len(task.get("substitutes", []))) for task in pending)
        lines.extend(["", "suplentes · " + ", ".join(alternates),
                      f"estimación alta con suplentes · {format_number(max_tokens)} tokens."])
    if plan.get("max_tokens"):
        lines.append(f"presupuesto estimado · {format_number(plan['max_tokens'])} tokens.")
    if plan.get("project"):
        lines.append("archivos que se enviarán · " + ", ".join(plan["project"]["files"]))
    lines.extend(["", f"dossier · {plan['id']}", "se enviarán las subtareas a los proveedores indicados."])
    return "\n".join(lines)
