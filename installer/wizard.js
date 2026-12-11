"use strict";

(() => {
  const TOKEN = window.__FK_SETUP_TOKEN__ || "";
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (value) =>
    String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[char]);

  const state = {
    data: null,
    target: "",
    inspect: null,
    includeIso: false,
    licenseKey: "",
    job: null,
    polling: null,
  };

  function showError(message) {
    const box = $("#global-error");
    if (!box) return;
    box.textContent = message;
    box.hidden = false;
  }

  function clearError() {
    const box = $("#global-error");
    if (box) box.hidden = true;
  }

  function updateInstallEnabled() {
    const button = $("#install-btn");
    const agree = $("#agree-licence");
    if (button) button.disabled = !(agree && agree.checked);
  }

  function showStep(number) {
    $$(".pane").forEach((pane) => pane.classList.toggle("is-active", Number(pane.dataset.step) === number));
    $$(".step").forEach((step) => {
      const n = Number(step.dataset.stepLink);
      step.classList.toggle("is-active", n === number);
      step.classList.toggle("is-done", n < number);
      if (n === number) step.setAttribute("aria-current", "step");
      else step.removeAttribute("aria-current");
    });
    const first = document.querySelector(`.pane[data-step="${number}"]`);
    first?.focus?.();
  }

  async function api(path, body) {
    const options = {
      headers: { "X-FK-Setup-Token": TOKEN, Accept: "application/json" },
      cache: "no-store",
    };
    if (body !== undefined) {
      options.method = "POST";
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, options);
    } catch {
      throw new Error("The local setup server stopped. Start fieldkit_setup.py again.");
    }
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (!response.ok) throw new Error((data && data.error) || `Request failed (${response.status}).`);
    return data;
  }

  function normaliseKey(value) {
    const raw = String(value || "").toUpperCase().replace(/[^0-9A-Z]/g, "");
    if (!/^HK[0-9A-Z]{20}$/.test(raw)) return "";
    return `HK-${raw.slice(2).match(/.{4}/g).join("-")}`;
  }

  function humanBytes(value) {
    let n = Number(value) || 0;
    if (n < 1024) return `${Math.round(n)} B`;
    const units = ["KB", "MB", "GB", "TB"];
    let i = -1;
    while (n >= 1024 && i < units.length - 1) {
      n /= 1024;
      i += 1;
    }
    return `${n.toFixed(n >= 10 ? 1 : 2)} ${units[i]}`;
  }

  function renderTargets() {
    const host = $("#targets");
    if (!host) return;
    const targets = state.data?.targets || [];
    if (!targets.length) {
      host.innerHTML = '<div class="hint">No mounted drives were detected. Type a folder path below.</div>';
      return;
    }
    host.innerHTML = targets.map((target) => {
      const selected = target.path === state.target ? " is-selected" : "";
      const kind = target.removable ? "Removable" : target.kind || "Drive";
      return `<button class="target${selected}" type="button" data-target="${esc(target.path)}">
        <span class="target__body">
          <span class="target__name">${esc(target.label || target.path)}</span>
          <span class="target__path">${esc(target.path)}</span>
        </span>
        <span class="target__meta"><strong>${esc(humanBytes(target.free))} free</strong>${esc(kind)}${target.writable ? "" : " · read only"}</span>
      </button>`;
    }).join("");
  }

  function renderInspect(info) {
    const host = $("#inspect");
    const preview = $("#install-preview");
    state.inspect = info;
    const problems = (info?.errors || []).map((text) => `<div class="bad">${esc(text)}</div>`).join("");
    const warnings = (info?.warnings || []).map((text) => `<div class="warn">${esc(text)}</div>`).join("");
    const body = info?.ok
      ? `<strong>${esc(info.install_path)}</strong>
         <div>${esc(info.free_human)} free · ${esc(info.required_human)} needed${info.has_iso ? ` · rescue image ${esc(info.iso_bytes ? humanBytes(info.iso_bytes) : "not included")}` : ""}</div>
         ${warnings}${problems}`
      : `<div class="bad">${esc((info?.errors || ["Choose a target first."]).join(" "))}</div>`;
    if (host) {
      host.innerHTML = body;
      host.hidden = false;
    }
    if (preview) {
      preview.innerHTML = info?.ok
        ? `<strong>${esc(info.install_folder || "FieldKit")}</strong> will be created in <strong>${esc(info.target)}</strong>. ${esc(info.files || "")}${info.fieldkit_exists ? " An existing FieldKit folder is left alone." : ""}${info.handykit_exists ? " An older HandyKit folder is left alone." : ""}`
        : "Choose a target to preview the install path.";
    }
    const next = $("#target-next");
    if (next) next.disabled = !info?.can_install;
  }

  async function inspectTarget(path) {
    const target = String(path || "").trim();
    if (!target) return;
    state.target = target;
    renderTargets();
    clearError();
    try {
      const result = await api("/api/inspect", { target, include_iso: state.includeIso });
      renderInspect(result.inspect);
      if (!result.inspect?.can_install) {
        $("#target-next").disabled = true;
      }
    } catch (error) {
      renderInspect({ ok: false, errors: [error.message] });
      showError(error.message);
    }
  }

  function setIncludeIso(value) {
    state.includeIso = Boolean(value);
    if (state.target) inspectTarget(state.target);
  }

  function resetToStart() {
    state.target = "";
    state.inspect = null;
    state.job = null;
    state.includeIso = false;
    state.licenseKey = "";
    const iso = $("#include-iso");
    if (iso) iso.checked = false;
    const license = $("#license-key");
    if (license) license.value = "";
    const agree = $("#agree-licence");
    if (agree) agree.checked = false;
    const custom = $("#custom-target");
    if (custom) custom.value = "";
    const inspect = $("#inspect");
    if (inspect) inspect.hidden = true;
    const next = $("#target-next");
    if (next) next.disabled = true;
    const log = $("#progress-log");
    if (log) log.innerHTML = "";
    const retry = $("#retry-install");
    if (retry) retry.hidden = true;
    updateInstallEnabled();
    showStep(1);
  }

  async function startInstall() {
    if (!state.inspect?.can_install) {
      showError("Choose a target that can take the install first.");
      return;
    }
    if (!$("#agree-licence")?.checked) {
      showError("Tick the licence box before you install Field Kit.");
      return;
    }
    const key = normaliseKey(state.licenseKey || $("#license-key")?.value || "");
    if (!key) {
      showError("Enter a valid Field Kit licence key: HK-XXXX-XXXX-XXXX-XXXX-XXXX.");
      $("#license-key")?.focus();
      return;
    }
    state.licenseKey = key;
    clearError();
    const retry = $("#retry-install");
    if (retry) retry.hidden = true;
    const button = $("#install-btn");
    if (button) button.disabled = true;
    try {
      const response = await api("/api/install", {
        target: state.target,
        include_iso: state.includeIso,
        license_key: key,
      });
      state.job = response.job_id;
      showStep(4);
      pollJob(response.job_id);
    } catch (error) {
      showError(error.message);
      updateInstallEnabled();
    }
  }

  function renderJob(job) {
    const pct = Math.max(0, Math.min(100, Number(job.percent) || 0));
    $("#progress-pct").textContent = `${Math.round(pct)}%`;
    $("#progress-fill").style.width = `${pct}%`;
    $("#progress-message").textContent = job.message || "Working…";
    $("#progress-files").textContent = `${job.files_done || 0} files`;
    $("#progress-bytes").textContent = `${job.bytes_human || "0 B"} / ${job.total_human || "—"}`;
    const log = $("#progress-log");
    if (log && Array.isArray(job.log) && job.log.length) {
      log.innerHTML = job.log.map((line) => `<div>${esc(line)}</div>`).join("");
      log.scrollTop = log.scrollHeight;
    }
  }

  function renderDone(result) {
    $("#done-path").textContent = result.install_path;
    $("#done-files").textContent = result.files;
    $("#done-bytes").textContent = result.bytes_human;
    $("#done-iso").textContent = result.iso_included ? "Included" : "Not included";
    $("#done-license").textContent = result.license_active ? "Active · this computer" : "Not active";
    $("#done-time").textContent = `${result.elapsed}s`;
    $("#done-command").textContent = result.run_hint || `cd "${result.install_path}" && python3 handykit.py`;
    showStep(5);
  }

  async function pollJob(jobId) {
    clearInterval(state.polling);
    const tick = async () => {
      try {
        const response = await api(`/api/job/${encodeURIComponent(jobId)}`);
        const job = response.job;
        renderJob(job);
        if (job.status === "done") {
          clearInterval(state.polling);
          renderDone(job.result);
        } else if (job.status === "error") {
          clearInterval(state.polling);
          showError(job.error || "The install failed.");
          $("#progress-message").textContent = "The install failed. No partial folder was kept.";
          updateInstallEnabled();
          const retry = $("#retry-install");
          if (retry) retry.hidden = false;
        }
      } catch (error) {
        clearInterval(state.polling);
        showError(error.message);
      }
    };
    await tick();
    state.polling = setInterval(tick, 700);
  }

  async function copyCommand() {
    const text = $("#done-command").textContent;
    try {
      await navigator.clipboard.writeText(text);
      $("#copy-command").textContent = "Copied";
      setTimeout(() => { $("#copy-command").textContent = "Copy"; }, 1500);
    } catch {
      showError("The command could not be copied. Select it and copy it yourself.");
    }
  }

  function bind() {
    $("#start-btn").addEventListener("click", () => showStep(2));
    $("#targets").addEventListener("click", (event) => {
      const target = event.target.closest("[data-target]");
      if (!target) return;
      inspectTarget(target.dataset.target);
    });
    $("#check-target").addEventListener("click", () => {
      const value = $("#custom-target").value.trim();
      if (value) inspectTarget(value);
    });
    $("#custom-target").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        const value = $("#custom-target").value.trim();
        if (value) inspectTarget(value);
      }
    });
    $("#target-next").addEventListener("click", () => {
      if (state.inspect?.can_install) showStep(3);
    });
    $$("[data-back]").forEach((button) => {
      button.addEventListener("click", () => showStep(Number(button.dataset.back)));
    });
    $("#include-iso").addEventListener("change", (event) => setIncludeIso(event.target.checked));
    $("#license-key").addEventListener("input", (event) => {
      state.licenseKey = event.target.value;
    });
    $("#agree-licence").addEventListener("change", updateInstallEnabled);
    $("#install-btn").addEventListener("click", startInstall);
    $("#retry-install").addEventListener("click", () => {
      clearError();
      showStep(3);
    });
    $("#install-another").addEventListener("click", resetToStart);
    $("#copy-command").addEventListener("click", copyCommand);
    $("#done-start").addEventListener("click", (event) => {
      event.preventDefault();
      showError("The setup is complete. Keep this tab open or close it, then run the command shown above in the installed folder.");
    });
  }

  function renderSystem(system) {
    if (!system.os) return;
    $("#sys-os").textContent = `${system.os}${system.architecture ? ` · ${system.architecture}` : ""}`;
    $("#sys-cpu").textContent = system.cpu ? `${system.cpu} · ${system.cores} cores` : "—";
    $("#sys-mem").textContent = system.memory_human || "—";
    $("#sys-python").textContent = system.python || "—";
    $("#sys-free").textContent = system.free_human || "—";
    const guide = $("#sys-guide");
    if (guide) {
      guide.innerHTML = (system.guide || []).map((step, index) =>
        `<li><span>${index + 1}</span><div><strong>${esc(step.title)}</strong><p>${esc(step.text)}</p></div></li>`
      ).join("");
    }
  }

  async function load() {
    bind();
    try {
      const data = await api("/api/state");
      state.data = data;
      $("#setup-version").textContent = `Setup ${data.setup_version}`;
      $("#welcome-setup").textContent = data.setup_version;
      $("#welcome-app").textContent = data.app_version;
      $("#welcome-size").textContent = data.payload_bytes_human;
      $("#welcome-iso").textContent = data.has_iso ? data.iso_bytes_human : "Not in this package";
      renderSystem(data.system || {});
      if (data.has_iso) $("#iso-option").classList.remove("hidden");
      if (!data.payload_ready) {
        showError(data.payload_error || "The installer payload is incomplete.");
        $("#start-btn").disabled = true;
      }
      renderTargets();
      updateInstallEnabled();
      showStep(1);
    } catch (error) {
      showError(error.message);
    }
  }

  document.addEventListener("DOMContentLoaded", load);
})();
