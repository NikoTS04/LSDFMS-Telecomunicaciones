"use strict";

const byId = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 });
const labels = {
  wait: "Esperar acceso exclusivo", acquired: "Bloqueo adquirido",
  count: "Contar activos", extract: "Extraer claves",
  sort: "Ordenar", write: "Escribir temporal", publish: "Publicar índices",
  "external-sort-merge": "Ordenación externa y merge",
  inspect: "Inspeccionar", compact: "Compactar", merge: "Unificar temporales",
  verify: "Verificar", commit: "COMMIT", swap: "Reemplazar archivos",
  recover: "Recuperar mantenimiento", completed: "Completado", failed: "Fallido",
};
const explanations = {
  wait: "La operación espera acceso exclusivo. Las mutaciones y búsquedas en curso deben terminar antes de modificar los archivos o índices.",
  acquired: "El motor tiene acceso exclusivo. Las nuevas búsquedas y mutaciones esperan hasta que termine la operación.",
  count: "Cuenta las cabeceras activas para dimensionar el índice. Los registros borrados lógicamente no se indexan.",
  extract: "Lee claves y ubicaciones (fileId, offset), saltando el payload variable. Cada columna tiene su propio hilo.",
  sort: "Ordena tuplas por clave y desempata por archivo y offset. No mueve los registros originales.",
  write: "Escribe entradas de índice de 20 bytes en un temporal, antes de publicar el resultado.",
  publish: "Tras esperar a los hilos de las tres columnas, publica los índices terminados.",
  "external-sort-merge": "El índice supera el presupuesto en memoria: se generan runs ordenadas y se mezclan en disco. Este evento agrupa esa ruta; no muestra sus subfases.",
  inspect: "Valida la estructura y cuenta activos antes de modificar los archivos.",
  compact: "Copia los registros activos a temporales y omite los borrados. Los originales aún no se han reemplazado.",
  merge: "Concatena los temporales limpios en un único archivo, conservando el orden físico de los activos.",
  verify: "Verifica bytes, número de registros y ausencia de borrados en el archivo unificado.",
  commit: "Persiste el punto de recuperación: desde aquí, recover debe terminar el intercambio, no asumir que los originales están intactos.",
  swap: "Publica F_1.dat y elimina los archivos sustituidos. Los offsets antiguos ya no se pueden utilizar.",
  recover: "Retoma un mantenimiento pendiente según su marcador. No todas las fases normales necesitan repetirse.",
  completed: "Este carril terminó. El motor solo declara éxito cuando todas las fases necesarias han finalizado.",
  failed: "La operación falló. No equivale a una ejecución completada; revise el estado de recuperación antes de continuar.",
};
const origins = { startup: "Arranque", manual: "Manual", automatic: "Automático" };
let snapshot = null;
let selectedId = null;
let replayRun = null;
let cursor = 0;
let sending = false;
let connected = false;

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function notify(message, error = false) {
  const el = byId("feedback");
  el.hidden = false;
  el.className = "notice " + (error ? "error" : "good");
  el.textContent = message;
}

async function api(path, body) {
  const headers = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    headers.Authorization = "Bearer " + byId("admin-token").value;
  }
  const response = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST", headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store", signal: AbortSignal.timeout(15000),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
  return data;
}

function controls() {
  const enabled = connected && snapshot?.controlsEnabled && byId("admin-token").value.length > 0 && !sending;
  byId("toggle-mode").disabled = !enabled;
  byId("run-index").disabled = !enabled || snapshot.busy;
  byId("run-pack").disabled = !enabled || snapshot.busy;
}

function chosen() {
  return replayRun || snapshot?.operations.find((run) => run.id === selectedId) || snapshot?.operations[0];
}

function bytes(value) {
  return value === undefined ? "—" : number.format(value / 1048576) + " MiB";
}

function history() {
  const items = snapshot.operations.map((run) => {
    const button = node("button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(run.id === chosen()?.id));
    button.append(node("strong", run.kind + " · " + (labels[run.status] || "En ejecución")),
      node("small", new Date(run.at).toLocaleTimeString("es-PE") + " · " +
        (origins[run.origin] || run.origin) + " · " + number.format(run.durationUs / 1000) + " ms"));
    button.addEventListener("click", () => {
      selectedId = run.id;
      replayRun = null;
      render();
    });
    return button;
  });
  byId("history").replaceChildren(...items);
}

function comparison(run, complete) {
  const rows = [
    ["Archivos de datos", "files"], ["Registros físicos", "totalRecords"],
    ["Activos", "activeRecords"], ["Borrados lógicos", "deletedRecords"],
    ["Referencias en delta", "deltaRecords"], ["Versión de datos", "dataVersion"],
    ["Versión del índice", "indexVersion"], ["Datos (bytes)", "dataBytes"],
  ];
  const table = node("table");
  const head = node("tr");
  ["Medida", "Antes", "Después"].forEach((text) => head.append(node("th", text)));
  table.append(head);
  const format = (value) => value === undefined ? "—" : number.format(value);
  for (const [label, key] of rows) {
    const row = node("tr");
    row.append(node("th", label), node("td", format(run.before[key])),
      node("td", complete ? format(run.after[key]) : "—"));
    table.append(row);
  }
  for (const column of ["phone", "timestamp", "size"]) {
    const row = node("tr");
    const describe = (metrics) => {
      const idx = metrics.indexes?.[column];
      return idx ? format(idx.entries) + " entradas · " + format(idx.bytes) + " bytes" : "—";
    };
    row.append(node("th", "Índice " + column), node("td", describe(run.before)),
      node("td", complete ? describe(run.after) : "—"));
    table.append(row);
  }
  byId("comparison").replaceChildren(table);
}

function render() {
  if (!snapshot) return;
  history();
  const run = chosen();
  if (!run) return;
  const reviewing = replayRun !== null;
  const events = reviewing ? run.events.slice(0, cursor + 1) : run.events;
  const complete = run.status !== "running" && (!reviewing || cursor === run.events.length - 1);
  byId("operation-title").textContent = run.kind;
  byId("view-mode").textContent = reviewing ? "Repetición · paso " + (cursor + 1) + "/" + run.events.length :
    run.status === "running" ? "En vivo" : "Registro completo";
  byId("operation-summary").textContent = (origins[run.origin] || run.origin) + " · " +
    new Date(run.at).toLocaleString("es-PE") + " · " + (labels[run.status] || "En ejecución") +
    " · Tiempo total original: " + number.format(run.durationUs / 1000) + " ms" +
    (run.error ? " · " + run.error : "");
  const last = events.at(-1);
  byId("explanation").textContent = last ? explanations[last.phase] || last.phase : "Esperando eventos.";
  const lanes = new Map();
  for (const event of events) {
    if (!lanes.has(event.lane)) lanes.set(event.lane, []);
    lanes.get(event.lane).push(event);
  }
  byId("lanes").replaceChildren(...Array.from(lanes, ([lane, steps]) => {
    const el = node("div", undefined, "lane");
    el.append(node("strong", { engine: "Motor", pack: "PACK", index: "INDEX" }[lane] || lane));
    for (const step of steps) el.append(node("span", labels[step.phase] || step.phase));
    return el;
  }));
  byId("events").replaceChildren(...events.map((event, index) => {
    const item = node("li");
    const following = events.slice(index + 1).find((next) => next.lane === event.lane);
    const duration = following ? " · " + number.format((following.elapsedUs - event.elapsedUs) / 1000) + " ms" : "";
    item.append(node("strong", "+" + number.format(event.elapsedUs / 1000) + " ms · " +
      event.lane + " · " + (labels[event.phase] || event.phase) + duration),
    node("code", " [" + event.thread + "]"));
    return item;
  }));
  comparison(run, complete);
  byId("replay").disabled = run.status === "running" || !run.events.length;
  byId("previous").disabled = !reviewing || cursor === 0;
  byId("next").disabled = !reviewing || cursor >= run.events.length - 1;
  byId("live").disabled = !reviewing;
}

async function refresh() {
  try {
    const [processes, status] = await Promise.all([api("processes"), api("status")]);
    snapshot = processes;
    connected = true;
    byId("connection").textContent = "Servidor conectado";
    byId("connection").className = "badge dot good";
    byId("mode").textContent = processes.manual ? "Manual · automático pausado" : "Automático";
    byId("toggle-mode").textContent = processes.manual ? "Activar automático" : "Activar modo manual";
    byId("control-help").textContent = processes.controlsEnabled ?
      "Introduzca la clave del servidor para utilizar los controles. La consola CDR sigue disponible en su pestaña." :
      "Vista de solo lectura. Configure LSDFMS_ADMIN_TOKEN en el servidor para habilitar los controles.";
    byId("record-count").textContent = number.format(status.activeRecords) + " / " + number.format(status.deletedRecords);
    byId("versions").textContent = status.dataVersion + " / " + status.indexVersion + (status.stale ? " · desactualizado" : " · actualizado");
    byId("queue").textContent = number.format(status.queueDepth);
    byId("heap").textContent = bytes(processes.heapUsedBytes) + " / " + bytes(processes.heapMaxBytes);
    render();
  } catch (error) {
    connected = false;
    byId("connection").textContent = "Sin conexión";
    byId("connection").className = "badge dot warning";
    notify("No se pudo actualizar el panel. " + error.message, true);
  } finally {
    controls();
  }
}

async function command(path, body) {
  if (sending) return;
  sending = true;
  controls();
  try {
    await api(path, body);
    notify(path.endsWith("mode") ? "Modo actualizado para todo el servicio." :
      "Solicitud aceptada. El historial mostrará su ejecución.");
    await refresh();
  } catch (error) {
    notify(error.message, true);
  } finally {
    sending = false;
    controls();
  }
}

byId("admin-token").addEventListener("input", controls);
byId("toggle-mode").addEventListener("click", () => command("processes/mode", { manual: !snapshot.manual }));
byId("run-index").addEventListener("click", () => command("processes/index", {}));
byId("run-pack").addEventListener("click", () => {
  if (confirm("PACK eliminará físicamente los borrados y cambiará las ubicaciones. ¿Continuar?")) {
    void command("processes/pack", {});
  }
});
byId("replay").addEventListener("click", () => {
  replayRun = structuredClone(chosen());
  cursor = 0;
  render();
});
byId("previous").addEventListener("click", () => { cursor--; render(); });
byId("next").addEventListener("click", () => { cursor++; render(); });
byId("live").addEventListener("click", () => { replayRun = null; render(); });
byId("follow").addEventListener("click", () => {
  selectedId = null;
  replayRun = null;
  render();
});

async function poll() {
  if (!document.hidden) await refresh();
  setTimeout(poll, 1500);
}
void poll();
