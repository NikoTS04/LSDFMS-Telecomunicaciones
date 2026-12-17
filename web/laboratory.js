/* Panel aislado: no altera la lógica de la consola ni el visor de procesos. */
(() => {
  "use strict";
  const el = (id) => document.getElementById(id);
  const format = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 });
  let state = null;
  let selected = null;
  let sending = false;
  let online = false;
  function node(tag, text) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    return element;
  }
  function name(row) {
    return row.mode === "sequential" ? "Secuencial" : "Paralelo · " + row.workers + " trabajador(es)";
  }
  function controls() {
    el("lab-start").disabled = !online || !state?.enabled || state.busy ||
      state.cooldownMs > 0 || sending || !el("admin-token").value;
  }
  async function request(body) {
    const response = await fetch("/api/lab/runs", {
      method: body ? "POST" : "GET", cache: "no-store",
      headers: body ? { "Content-Type": "application/json", Authorization: "Bearer " + el("admin-token").value } : {},
      body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(15000),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
    return data;
  }
  function table(headers, rows) {
    const result = node("table");
    const head = node("tr");
    headers.forEach((text) => head.append(node("th", text)));
    result.append(head);
    rows.forEach((values) => {
      const row = node("tr");
      values.forEach((text) => row.append(node("td", text)));
      result.append(row);
    });
    return result;
  }
  function render() {
    const selector = el("lab-history");
    selector.replaceChildren(...state.history.map((run) => {
      const option = node("option", run.operation + " · " + new Date(run.at).toLocaleTimeString("es-PE") + " · " + run.status);
      option.value = run.id;
      return option;
    }));
    const run = state.history.find((r) => r.id === selected) || state.history[0];
    if (!run) return;
    selector.value = run.id;
    el("lab-summary").textContent = run.operation + " · " + run.status + " · " + run.stage +
      " · " + run.rows.length + "/" + (run.plannedTrials ?? "…") + " ejecuciones" +
      (run.dataBytes !== undefined ? " · " + format.format(run.dataBytes / 1048576) + " MiB · " +
        run.activeRecords + " activos · " + run.deletedRecords + " borrados" : "") +
      (run.injectedDeletes ? " · " + run.injectedDeletes + " borrados añadidos solo en la copia" : "") +
      (run.reclaimedBytes !== undefined ? " · " + format.format(run.reclaimedBytes) + " bytes recuperados en la copia" : "") +
      (run.error ? " · " + run.error : "") + (run.cleanupError ? " · " + run.cleanupError : "");
    el("lab-results").replaceChildren(table(
      ["Motor", "Muestras", "Mediana (ms)", "Speedup", "Eficiencia*"],
      run.summary.map((r) => [name(r), String(r.samples), format.format(r.medianUs / 1000),
        format.format(r.speedupMilli / 1000) + "×", format.format(r.efficiencyMilli / 10) + "%"])));
    const maximum = Math.max(1, ...run.summary.map((r) => r.medianUs));
    el("lab-chart").replaceChildren(...run.summary.map((r) => {
      const label = node("label", name(r) + " · " + format.format(r.medianUs / 1000) + " ms");
      const bar = node("meter");
      bar.min = 0;
      bar.max = maximum;
      bar.value = r.medianUs;
      label.append(bar);
      return label;
    }));
    el("lab-raw").replaceChildren(table(
      ["Motor", "Repetición", "Total (ms)", "PACK (ms)", "Reindexación (ms)", "Validación"],
      run.rows.map((r) => [name(r), String(r.repetition), format.format(r.elapsedUs / 1000),
        run.operation === "PACK" ? format.format(r.packUs / 1000) : "—",
        run.operation === "PACK" ? format.format(r.indexUs / 1000) : "—",
        r.validated ? "Correcta" : "Fallida"])));
    el("lab-integrity").textContent = JSON.stringify({
      equivalent: run.equivalent ?? "verificación en curso",
      indexHashes: run.indexHashes, heapMiB: run.heapMiB, javaVersion: run.javaVersion,
      sourceHashes: run.sourceHashes, dataBytes: run.dataBytes, packedBytes: run.packedBytes,
      os: run.os, availableProcessors: run.availableProcessors, indexMode: run.indexMode,
    }, null, 2);
  }
  async function refresh() {
    try {
      state = await request();
      online = true;
      el("lab-state").textContent = state.busy ? "En ejecución" :
        state.cooldownMs > 0 ? "Pausa · " + Math.ceil(state.cooldownMs / 1000) + " s" : "En espera";
      el("lab-help").textContent = state.enabled ?
        "Use la clave de demostración de arriba. Máximo 16 MiB, una sesión a la vez, 1–3 repeticiones y pausa de 10 segundos entre sesiones. Se guardan los últimos 5 resultados." :
        "Solo lectura. Configure LSDFMS_LAB_ENABLED=true y LSDFMS_ADMIN_TOKEN en Render para habilitarlo.";
      render();
    } catch (error) {
      online = false;
      el("lab-state").textContent = "Sin conexión";
      el("lab-feedback").textContent = error.message;
    }
    controls();
  }
  el("admin-token").addEventListener("input", controls);
  el("lab-history").addEventListener("change", () => { selected = el("lab-history").value; render(); });
  el("lab-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending || el("lab-start").disabled) return;
    const workers = [...document.querySelectorAll('input[name="lab-workers"]:checked')].map((input) => Number(input.value));
    if (!workers.length) {
      el("lab-feedback").textContent = "Seleccione al menos un número de trabajadores.";
      return;
    }
    sending = true;
    controls();
    try {
      const response = await request({
        operation: el("lab-operation").value, repetitions: Number(el("lab-repetitions").value),
        workers: workers.join(","), injectDeletes: el("lab-deletes").checked,
      });
      selected = response.id;
      el("lab-feedback").textContent = "Comparación aceptada. Preparando copia aislada…";
      await refresh();
    } catch (error) {
      el("lab-feedback").textContent = error.message;
    } finally {
      sending = false;
      controls();
    }
  });
  async function poll() {
    if (!document.hidden) await refresh();
    setTimeout(poll, 1500);
  }
  void poll();
})();
