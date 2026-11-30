"use strict";

const token = location.hash.slice(1) || sessionStorage.getItem("ia-session");
if (location.hash.length > 1) {
  sessionStorage.setItem("ia-session", token);
  history.replaceState(null, "", location.pathname);
}
const $ = (id) => document.getElementById(id);
const labels = {
  awaiting_approval: "Por aprobar", approved: "En cola", running: "En marcha",
  pending: "Pendiente", budget_wait: "Espera presupuesto", paused: "Pausado",
  failed: "Falló", skipped: "Omitido", done: "Completado", basic: "Básico", standard: "Estándar", critical: "Exigente"
};
const titles = {
  dashboard: ["Actividad", "Prepara un plan, revísalo y decide cuándo arrancar."],
  accounts: ["Cuentas", "Activa proveedores, configura modelos y consulta el estado de sus cuotas."],
  profiles: ["Perfiles", "Guarda una combinación de proveedores, presupuesto y revisión."],
  history: ["Historial", "Compara lo que tardó cada modelo y qué resultados aceptaste."]
};
let view = "dashboard", selected = null, state = null, inventory = null, liveSignature = null;
let updating = false;
const number = (n) => new Intl.NumberFormat("es-ES").format(n);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const section = (heading) => {
  const node = el("section", null, "card stack");
  if (heading) node.append(el("h2", heading));
  return node;
};
const field = (title, control, inline = false) => {
  const label = el("label", null, inline ? "inline" : "");
  label.append(inline ? control : document.createTextNode(title));
  label.append(inline ? document.createTextNode(title) : control);
  return label;
};
const input = (value = "", type = "text") => {
  const node = el("input");
  node.type = type;
  node.value = value;
  return node;
};
const action = (title, handler, primary = false) => {
  const node = el("button", title, primary ? "primary" : "");
  node.type = "button";
  node.onclick = async () => {
    node.disabled = true;
    try { await handler(); }
    catch (error) { notice(error.message, true); }
    finally { node.disabled = false; }
  };
  return node;
};
const badge = (key) => el("span", labels[key] || key, "badge " + key);
const details = (title, content) => {
  const node = el("details");
  node.append(el("summary", title), el("pre", content));
  return node;
};
function notice(text, bad = false) {
  const node = $("notice");
  node.textContent = text;
  node.hidden = !text;
  node.className = bad ? "error" : "";
}
async function api(path, body) {
  if (!token) throw new Error("Abre el panel desde Claude con team_panel.");
  const response = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "No se pudo completar la acción.");
  return data;
}
async function refresh(force = false) {
  if (updating) return;
  updating = true;
  try {
    state = await api("/api/overview");
    if (view !== "dashboard" && !force) return;
    if (!selected && state.plans.length) selected = state.plans[0].id;
    const plan = view === "dashboard" && selected ? await api("/api/plan/" + selected) : null;
    const signature = JSON.stringify([state.plans, plan]);
    if (force || signature !== liveSignature) {
      liveSignature = signature;
      render(plan);
    }
  } catch (error) { notice(error.message, true); }
  finally { updating = false; }
}
function render(plan) {
  const [title, subtitle] = titles[view];
  $("title").textContent = title;
  $("subtitle").textContent = subtitle;
  $("summary").replaceChildren();
  for (const button of document.querySelectorAll("nav button")) {
    if (view === button.dataset.view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  const screens = {dashboard: () => dashboard(plan), accounts, profiles, history: historyView};
  $("content").replaceChildren(screens[view]());
}
function quickStart() {
  const card = section("Tu primera tarea");
  card.append(el("p", "Puedes probar el flujo sin conectar ninguna IA."));
  const steps = el("ol", null, "guide");
  for (const [title, description] of [
    ["Pide una tarea", "En Claude Desktop, escribe /irelevo y añade lo que quieres hacer."],
    ["Revisa la propuesta", "Mira el reparto entre IAs, los pasos y las herramientas sugeridas."],
    ["Da el visto bueno", "Autoriza cuando estés conforme. El avance y los resultados aparecerán aquí."]
  ]) {
    const step = el("li");
    step.append(el("strong", title), el("p", description));
    steps.append(step);
  }
  card.append(steps);
  return card;
}
function dashboard(plan) {
  const oldDetails = new Set([...document.querySelectorAll("details[open] summary")].map(n => n.textContent));
  for (const [label, value] of [
    ["En marcha", state.plans.filter(p => ["approved", "running"].includes(p.status)).length],
    ["Por aprobar", state.plans.filter(p => p.status === "awaiting_approval").length],
    ["Proveedores activos", Object.values(state.settings).filter(p => p.enabled).length]
  ]) {
    const node = el("div", null, "metric");
    node.append(el("small", label), el("strong", value));
    $("summary").append(node);
  }
  const layout = el("div", null, "split");
  const list = section("Dossiers");
  list.classList.add("list");
  for (const item of state.plans) {
    const button = action(item.goal, async () => { selected = item.id; await refresh(true); });
    if (selected === item.id) button.setAttribute("aria-pressed", "true");
    button.append(document.createTextNode(" · " + (labels[item.status] || item.status)));
    list.append(button);
  }
  if (!state.plans.length) list.append(el("p", "Todavía no hay dossiers."));
  const pane = plan ? dossier(plan) : quickStart();
  for (const item of pane.querySelectorAll("details")) item.open = oldDetails.has(item.firstChild.textContent);
  layout.append(list, pane);
  return layout;
}
function dossier(plan) {
  const pane = section();
  const title = el("div", null, "row between");
  title.append(el("h2", plan.goal), badge(plan.status));
  pane.append(title);
  const profile = state.preferences.profiles[plan.profile];
  if (profile) pane.append(el("small", "Perfil · " + profile.label));
  if (plan.demonstration) pane.append(el("p", "Simulación local. Las tareas no se envían a proveedores."));
  else {
    pane.append(el("p", "Estimación inicial · " + plan.estimated_tokens.map(number).join("–") + " tokens"));
    if (plan.max_tokens) {
      const gauge = el("progress");
      gauge.max = plan.max_tokens;
      gauge.value = plan.charged_tokens;
      gauge.setAttribute("aria-label", "Presupuesto del dossier");
      pane.append(el("p", number(plan.charged_tokens) + " de " + number(plan.max_tokens) + " tokens contabilizados"), gauge);
    }
  }
  if (plan.project) pane.append(el("p", "Repositorio · " + plan.project.path + " · " + plan.project.branch),
    details("Archivos autorizados", plan.project.files.join("\n")));
  if (plan.error) pane.append(el("p", plan.error));
  if (plan.status === "awaiting_approval") {
    pane.append(el("p", "Todo está listo para revisión. Las IAs empiezan cuando autorices.", "next-step"));
  }
  const taskCount = plan.tasks.filter(task => task.status === "done").length;
  pane.append(el("h2", "Cómo se hará"), el("small", taskCount + " de " + plan.tasks.length + " subtareas completadas"));
  for (const note of plan.notes || []) pane.append(el("p", note));
  for (const [status, label] of [["available", "Herramientas que ya puedes usar"], ["recommended", "Herramientas opcionales para añadir"]]) {
    const tools = (plan.tooling || []).filter(tool => tool.status === status);
    if (!tools.length) continue;
    const group = section(label);
    group.append(el("p", status === "available" ? "Estas herramientas se detectaron en la sesión de Claude."
      : "Consulta qué aportan y qué necesitan antes de decidir si quieres añadirlas."));
    for (const tool of tools) {
      const info = el("div", null, "stack");
      info.append(el("h3", tool.name), el("p", tool.purpose));
      if (tool.source) info.append(el("small", tool.source));
      if (tool.requirements) info.append(el("small", tool.requirements));
      if (tool.url?.startsWith("https://")) {
        const link = el("a", "Consultar fuente");
        link.href = tool.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        info.append(link);
      }
      group.append(info);
    }
    pane.append(group);
  }
  for (const task of plan.tasks) pane.append(taskCard(plan, task));
  if (["paused", "awaiting_approval"].includes(plan.status)) {
    const bar = el("div", null, "row");
    const cap = input(plan.max_tokens ?? "", "number");
    cap.min = 1;
    if (!plan.demonstration && plan.max_tokens) bar.append(field("Límite estimado de tokens", cap));
    bar.append(action(plan.status === "paused" ? "Autorizar reanudación" : "Autorizar ejecución", async () => {
      const amount = cap.value ? Number(cap.value) : undefined;
      const prompt = plan.demonstration ? "¿Ejecutar las subtareas de la demo local?"
        : "¿Autorizar el envío de las subtareas a los proveedores y suplentes que figuran en el dossier?"
          + (amount ? " Presupuesto estimado: " + number(amount) + " tokens." : "");
      if (!confirm(prompt)) return;
      await api("/api/approve", {id: plan.id, max_tokens: amount});
      await refresh(true);
    }, true));
    pane.append(bar);
  }
  if (plan.status === "done" && !plan.integrated && plan.tasks.some(t => t.repository_result?.commit)) {
    pane.append(action("Integrar cambios en " + plan.project.branch, async () => {
      if (!confirm("¿Integrar los commits revisados en la rama " + plan.project.branch + "?")) return;
      await api("/api/integrate", {id: plan.id});
      await refresh(true);
    }, true));
  }
  if (plan.integrated) pane.append(el("p", "Integrado · " + plan.integrated.slice(0, 12)));
  return pane;
}
function taskCard(plan, task) {
  const card = el("article", null, "card stack");
  const row = el("div", null, "row between");
  row.append(el("h3", task.id), badge(task.status));
  card.append(row, el("p", task.prompt), el("small", task.provider + " · " + task.model
    + (task.seconds === undefined ? "" : " · " + task.seconds + " s")
    + (task.historical_runs ? " · " + task.historical_runs + " tareas previas comparables" : "")));
  if (task.depends_on.length) card.append(el("small", "Espera a · " + task.depends_on.join(", ")));
  if (task.substitutes?.length) card.append(el("small", "Relevos · " +
    task.substitutes.map(item => item.provider + " / " + item.model).join(" → ")));
  if (task.error) card.append(el("p", task.error));
  if (task.attempts?.length) card.append(details("Intentos de " + task.id,
    task.attempts.map(item => item.provider + " · " + item.model + " · " + (item.error || "Completado")
      + (item.charge === undefined ? "" : " · " + number(item.charge) + " tokens contabilizados")).join("\n")));
  if (task.checkpoint) card.append(details("Trabajo parcial de " + task.id, task.checkpoint));
  if (task.result) card.append(details("Resultado de " + task.id, task.result));
  if (task.repository_result?.diff) {
    card.append(details("Cambios de " + task.id, task.repository_result.diff),
      el("small", "Rama · " + task.repository_result.branch + " · " + task.repository_result.checks.join(", ")));
    for (const test of task.repository_result.tests || []) {
      card.append(details("Prueba · " + test.command.join(" ") + " · " + (test.exit_code ?? "sin código"),
        test.output || "Sin salida."));
    }
    if (["done", "paused"].includes(plan.status)) card.append(action("Ejecutar una prueba en la rama", async () => {
      const raw = prompt('Escribe un comando de confianza como lista JSON, por ejemplo ["npm","test"]. Se ejecutará el código de la rama aislada.');
      if (!raw) return;
      const argv = JSON.parse(raw);
      if (!confirm("¿Ejecutar esta prueba local en la rama aislada?")) return;
      await api("/api/verify", {id: plan.id, task: task.id, argv});
      await refresh(true);
    }));
  }
  if (task.status === "done" && ["done", "paused"].includes(plan.status) && !plan.demonstration) {
    const actions = el("div", null, "row");
    for (const [key, value] of [["accepted", "Aceptar resultado"], ["returned", "Marcar para corrección"]]) {
      actions.append(action(task.feedback === key ? "✓ " + value : value, async () => {
        await api("/api/feedback", {id: plan.id, task: task.id, feedback: key});
        await refresh(true);
      }));
    }
    card.append(actions);
  }
  return card;
}
function accounts() {
  const layout = el("div", null, "stack");
  layout.append(action("Actualizar estado y cuotas", async () => {
    inventory = await api("/api/status");
    render(null);
  }));
  layout.append(el("p", "Activa las cuentas que quieras usar. Si alguna necesita iniciar sesión, copia su comando de conexión."));
  const grid = el("div", null, "grid");
  for (const [name, entry] of Object.entries(state.settings)) {
    const card = section(name);
    const status = inventory?.find(row => row.provider === name);
    if (status) {
      card.append(el("p", status.status));
      for (const window of status.quota || []) {
        const reset = window.resets_at_epoch ? " · reinicio " + new Date(window.resets_at_epoch * 1000).toLocaleString("es-ES") : "";
        card.append(el("small", window.bucket + " · " + (100 - window.used_percent) + "% restante" + reset));
      }
      if (!status.quota?.length) card.append(el("small", status.quota_hint || "Cuota sin lectura disponible."));
    }
    const enabled = input("", "checkbox");
    enabled.checked = entry.enabled;
    card.append(field("Proveedor activo", enabled, true));
    const fields = {};
    const advanced = el("details", null, "stack");
    advanced.append(el("summary", "Elegir modelos por nivel"));
    for (const level of ["basic", "standard", "critical"]) {
      const control = input(entry.models[level] || "");
      control.placeholder = status?.models?.[level] || "Detección automática";
      fields[level] = control;
      advanced.append(field(labels[level], control));
    }
    card.append(advanced);
    const commands = {claude: "claude auth login", codex: "codex login", antigravity: "agy"};
    if (commands[name]) {
      card.append(el("small", "Conexión en terminal · " + commands[name]),
        action("Copiar comando de conexión", async () => {
          await navigator.clipboard.writeText(commands[name]);
          notice("Comando copiado.");
        }));
    }
    card.append(action("Guardar cuenta", async () => {
      const models = Object.fromEntries(Object.entries(fields).map(([level, control]) => [level, control.value]));
      await api("/api/settings", {providers: {[name]: {enabled: enabled.checked, models}}});
      inventory = null;
      notice("Cuenta guardada.");
      await refresh(true);
    }));
    grid.append(card);
  }
  layout.append(grid);
  const custom = section("Añadir un adaptador");
  const name = input();
  const command = input();
  const model = input();
  command.placeholder = '["/ruta/al/adaptador"]';
  custom.append(field("Identificador", name), field("Comando JSON", command), field("Modelo básico", model),
    el("small", "Usa un adaptador local en el que confíes. Se ejecutará cuando lo autorices en un dossier."),
    action("Añadir proveedor", async () => {
      const key = name.value.trim();
      if (key in state.settings) throw new Error("Ya existe un proveedor con ese identificador.");
      await api("/api/settings", {providers: {[key]: {enabled: true, command: JSON.parse(command.value),
        models: {basic: model.value}}}});
      notice("Proveedor añadido.");
      await refresh(true);
    }));
  layout.append(custom);
  return layout;
}
function profiles() {
  const layout = el("div", null, "grid");
  for (const [key, profile] of [...Object.entries(state.preferences.profiles), ["", {}]]) {
    const card = section(profile.label || "Nuevo perfil");
    const name = input(profile.label || "");
    const identifier = input(key);
    const cap = input(profile.max_tokens || 35000, "number");
    const reserve = input(profile.reserve_claude ?? 20, "number");
    const review = input("", "checkbox");
    const economy = input("", "checkbox");
    const preferred = input("", "checkbox");
    review.checked = Boolean(profile.review);
    economy.checked = Boolean(profile.economy);
    preferred.checked = state.preferences.default === key;
    const selectedProviders = {};
    if (!key) card.append(field("Identificador, por ejemplo estudio", identifier));
    card.append(field("Nombre", name), field("Presupuesto estimado en tokens", cap),
      field("Cuota de Claude que quieres reservar (%)", reserve), field("Revisión por otra IA", review, true),
      field("Priorizar modelos básicos", economy, true), field("Usar por defecto", preferred, true),
      el("small", "Proveedores del perfil. Sin selección se usarán todas las cuentas activas."));
    for (const name of Object.keys(state.settings)) {
      const box = input("", "checkbox");
      box.checked = (profile.providers || []).includes(name);
      selectedProviders[name] = box;
      card.append(field(name, box, true));
    }
    card.append(action("Guardar perfil", async () => {
      const id = identifier.value.trim();
      await api("/api/settings", {default: preferred.checked ? id : undefined, profile: {
        key: id, label: name.value, max_tokens: Number(cap.value), reserve_claude: Number(reserve.value),
        review: review.checked, economy: economy.checked,
        providers: Object.keys(selectedProviders).filter(key => selectedProviders[key].checked)
      }});
      notice("Perfil guardado.");
      await refresh(true);
    }, !key));
    layout.append(card);
  }
  return layout;
}
function historyView() {
  const card = section("Rendimiento por modelo y nivel");
  const box = el("div", null, "scroll");
  const table = el("table");
  const head = el("tr");
  for (const title of ["Proveedor", "Modelo", "Nivel", "Tareas", "Aceptadas", "Devueltas", "Tiempo medio", "Tokens medios"]) head.append(el("th", title));
  table.append(head);
  for (const user of state.history) {
    const row = el("tr");
    const values = [user.provider, user.model, labels[user.level], user.runs, user.accepted, user.returned,
      user.timed ? (user.seconds / user.timed).toFixed(1) + " s" : "—",
      user.usage_n ? number(Math.round(user.tokens / user.usage_n)) + " (" + user.usage_n + " con lectura)" : "—"];
    for (const value of values) row.append(el("td", value));
    table.append(row);
  }
  box.append(table);
  card.append(box);
  if (!state.history.length) card.append(el("p", "Aquí aparecerán las primeras tareas reales que terminen."));
  return card;
}
document.querySelectorAll("nav button").forEach(button => {
  button.onclick = async () => {
    view = button.dataset.view;
    notice("");
    if (state) render(null);
    await refresh(true);
    if (view === "accounts" && !inventory) {
      try {
        inventory = await api("/api/status");
        if (view === "accounts") render(null);
      } catch (error) { if (view === "accounts") notice(error.message, true); }
    }
  };
});
document.querySelector(".brand").onclick = (event) => { event.preventDefault(); view = "dashboard"; refresh(true); };
$("demo").onclick = async () => {
  $("demo").disabled = true;
  try {
    const plan = await api("/api/demo", {});
    selected = plan.id;
    view = "dashboard";
    notice("Prueba lista. Pulsa Autorizar ejecución para ver cómo trabajan los dos agentes simulados.");
    await refresh(true);
  } catch (error) { notice(error.message, true); }
  finally { $("demo").disabled = false; }
};
refresh(true);
setInterval(() => { if (view === "dashboard" && !document.hidden && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) refresh(); }, 2000);
