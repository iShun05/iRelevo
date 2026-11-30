from datetime import datetime
from pathlib import Path

from .presentation import markdown


URI = "ui://irelevo/panel.html"
MIME = "text/html;profile=mcp-app"


def resource():
    return {"uri": URI, "name": "Panel de iRelevo", "mimeType": MIME,
            "text": Path(__file__).with_name("embedded_panel.html").read_text(encoding="utf-8")}


def data(team, refresh=True):
    from .panel import overview
    return {"accounts": team.statuses(team.configuration()) if refresh else [],
            "plans": overview(team)["plans"][:12]}


def fallback(data):
    lines = ["## iRelevo", "", "| cuenta | estado | cuota |", "| --- | --- | --- |"]
    for row in data["accounts"]:
        windows = row.get("quota", [])
        quota = "; ".join(f"{window['bucket']}: {window['used_percent']}% usado"
                          for window in windows) or row.get("quota_hint", "sin lectura")
        if windows:
            quota = "; ".join(
                f"{window['bucket']}: {window['used_percent']}% usado"
                + (f" (reinicio {datetime.fromtimestamp(window['resets_at_epoch']).astimezone():%d/%m %H:%M})"
                   if window.get("resets_at_epoch") else "") for window in windows)
            quota += f" · {row['quota_source']}"
        lines.append(f"| {markdown(row['provider'])} | {markdown(row['status'])} | {markdown(quota, 700)} |")
    if data["plans"]:
        lines.extend(["", "### planes recientes", ""])
        for plan in data["plans"]:
            lines.append(f"- {markdown(plan['goal'])} · {plan['status']} · `{plan['id']}`")
    lines.append("\nsi esta vista aparece como texto, tu cliente no ha renderizado el panel interactivo.")
    return "\n".join(lines)
