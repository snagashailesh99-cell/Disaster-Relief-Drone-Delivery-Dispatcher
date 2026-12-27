/* Main frontend controller connecting the UI to the FastAPI dispatch API. */

(function () {
  const api = window.DispatcherAPI;

  const DRONE_SPECS = {
    FIXED_WING: {
      speed: "14.0 km/tick",
      payload: "6.0 kg",
      range: "140 km",
      drain: "0.55 %/km",
      weather: "CLEAR, WINDY, STORM",
    },
    MULTI_ROTOR: {
      speed: "8.5 km/tick",
      payload: "12.0 kg",
      range: "75 km",
      drain: "1.05 %/km",
      weather: "CLEAR, WINDY",
    },
    HEAVY_LIFT: {
      speed: "6.5 km/tick",
      payload: "25.0 kg",
      range: "65 km",
      drain: "1.20 %/km",
      weather: "CLEAR, WINDY, STORM",
    },
  };

  let appState = null;
  let logFilter = "ALL";
  let playTimer = null;

  // Element references
  const els = {
    tickValue: document.getElementById("tickValue"),
    strategySelect: document.getElementById("strategySelect"),
    strategyDescription: document.getElementById("strategyDescription"),
    autoDispatchBtn: document.getElementById("autoDispatchBtn"),
    stepBtn: document.getElementById("stepBtn"),
    playPauseBtn: document.getElementById("playPauseBtn"),
    resetBtn: document.getElementById("resetBtn"),

    kpiActiveMissions: document.getElementById("kpiActiveMissions"),
    kpiTotalDistance: document.getElementById("kpiTotalDistance"),
    kpiAvailableDrones: document.getElementById("kpiAvailableDrones"),
    kpiFleetStatus: document.getElementById("kpiFleetStatus"),
    kpiPendingRequests: document.getElementById("kpiPendingRequests"),
    kpiCriticalPending: document.getElementById("kpiCriticalPending"),
    kpiFulfillmentRate: document.getElementById("kpiFulfillmentRate"),
    kpiCompletedCount: document.getElementById("kpiCompletedCount"),
    kpiAvgBattery: document.getElementById("kpiAvgBattery"),
    kpiDeliveredKg: document.getElementById("kpiDeliveredKg"),

    requestsList: document.getElementById("requestsList"),
    requestsCountBadge: document.getElementById("requestsCountBadge"),
    manualAssignForm: document.getElementById("manualAssignForm"),
    manualRequestSelect: document.getElementById("manualRequestSelect"),
    manualDroneSelect: document.getElementById("manualDroneSelect"),

    newRequestForm: document.getElementById("newRequestForm"),
    reqZoneSelect: document.getElementById("reqZoneSelect"),
    reqSupplySelect: document.getElementById("reqSupplySelect"),
    reqWeightInput: document.getElementById("reqWeightInput"),
    reqPrioritySelect: document.getElementById("reqPrioritySelect"),
    reqNotesInput: document.getElementById("reqNotesInput"),

    newDroneForm: document.getElementById("newDroneForm"),
    droneNameInput: document.getElementById("droneNameInput"),
    droneTypeSelect: document.getElementById("droneTypeSelect"),
    droneBaseSelect: document.getElementById("droneBaseSelect"),
    droneBatteryInput: document.getElementById("droneBatteryInput"),
    droneBatteryPreview: document.getElementById("droneBatteryPreview"),
    droneSpecPreview: document.getElementById("droneSpecPreview"),

    zonesList: document.getElementById("zonesList"),
    telemetryBody: document.getElementById("telemetryBody"),
    auditLogList: document.getElementById("auditLogList"),
    inspectorBar: document.getElementById("inspectorBar"),
    toastContainer: document.getElementById("toastContainer"),
  };

  const map = new window.TacticalMap(
    document.getElementById("sectorMap"),
    document.getElementById("mapTooltip"),
    renderInspector
  );

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function showToast(message, type = "info") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    els.toastContainer.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 4500);
  }

  function renderInspector(target) {
    if (!target) {
      els.inspectorBar.innerHTML =
        '<span class="inspector-muted">Click any base, drop zone, no-fly corridor, or drone on the grid to inspect telemetry.</span>';
      return;
    }
    if (target.kind === "drone") {
      const d = target.item;
      els.inspectorBar.innerHTML =
        `<span class="badge badge-${d.drone_type}">${d.drone_type}</span>` +
        `<strong>${escapeHtml(d.name)} (${escapeHtml(d.drone_id)})</strong>` +
        `<span class="badge badge-${d.status}">${d.status}</span>` +
        `<span>Bat ${d.battery_pct.toFixed(1)}%</span>` +
        `<span>Load ${d.current_payload_kg}/${d.max_payload_kg} kg</span>` +
        `<span>Cycles ${d.cycles_completed}</span>`;
    } else {
      const z = target.item;
      els.inspectorBar.innerHTML =
        `<span class="badge badge-neutral">${z.zone_type}</span>` +
        `<strong>${escapeHtml(z.name)} (${escapeHtml(z.zone_id)})</strong>` +
        `<span>Weather: ${z.weather}</span>` +
        `<span>(${z.location.x}, ${z.location.y}) km</span>` +
        (z.notes ? `<span class="inspector-muted">${escapeHtml(z.notes)}</span>` : "");
    }
  }

  function renderSpecPreview() {
    const spec = DRONE_SPECS[els.droneTypeSelect.value] || DRONE_SPECS.FIXED_WING;
    els.droneSpecPreview.innerHTML =
      `<div>Cruise: <strong>${spec.speed}</strong></div>` +
      `<div>Max Load: <strong>${spec.payload}</strong></div>` +
      `<div>Max Range: <strong>${spec.range}</strong></div>` +
      `<div>Base Drain: <strong>${spec.drain}</strong></div>` +
      `<div style="grid-column:1/-1">Weather OK: <strong>${spec.weather}</strong></div>`;
  }

  function renderAll(state) {
    appState = state;
    map.setState(state);

    // Header & strategies
    els.tickValue.textContent = state.tick;
    if (els.strategySelect.options.length !== state.strategies.length) {
      els.strategySelect.innerHTML = state.strategies
        .map((s) => `<option value="${s.key}">${escapeHtml(s.name)}</option>`)
        .join("");
    }
    els.strategySelect.value = state.active_strategy;
    const activeStrat = state.strategies.find((s) => s.key === state.active_strategy);
    els.strategyDescription.textContent = activeStrat ? activeStrat.description : "";

    // KPIs
    const k = state.kpis;
    els.kpiActiveMissions.textContent = k.active_missions;
    els.kpiTotalDistance.textContent = `${k.total_distance_km.toFixed(1)} km flown`;
    els.kpiAvailableDrones.textContent = `${k.available_drones} / ${k.total_drones}`;
    els.kpiFleetStatus.textContent = `${k.charging_drones} charging · ${k.maintenance_drones} maint`;
    els.kpiPendingRequests.textContent = k.pending_requests;
    els.kpiCriticalPending.textContent = `${k.critical_pending} critical awaiting`;
    els.kpiFulfillmentRate.textContent = `${k.fulfillment_rate_pct.toFixed(1)}%`;
    els.kpiCompletedCount.textContent = `${k.completed_requests} completed`;
    els.kpiAvgBattery.textContent = `${k.avg_battery_pct.toFixed(1)}%`;
    els.kpiDeliveredKg.textContent = `${k.delivered_payload_kg.toFixed(1)} kg`;

    renderDropdowns(state);
    renderRequests(state);
    renderZones(state);
    renderTelemetry(state);
    renderLogs(state);
  }

  function renderDropdowns(state) {
    const dropZones = state.zones.filter((z) => z.zone_type === "DROP_ZONE");
    const bases = state.zones.filter((z) => z.zone_type === "BASE");

    const prevZone = els.reqZoneSelect.value;
    els.reqZoneSelect.innerHTML = dropZones
      .map((z) => `<option value="${z.zone_id}">${escapeHtml(z.zone_id)} · ${escapeHtml(z.name)} (${z.weather})</option>`)
      .join("");
    if (prevZone && dropZones.some((z) => z.zone_id === prevZone)) els.reqZoneSelect.value = prevZone;

    const prevBase = els.droneBaseSelect.value;
    els.droneBaseSelect.innerHTML = bases
      .map((b) => `<option value="${b.zone_id}">${escapeHtml(b.name)} (${b.zone_id})</option>`)
      .join("");
    if (prevBase && bases.some((b) => b.zone_id === prevBase)) els.droneBaseSelect.value = prevBase;

    const pending = state.requests.filter((r) => r.status === "PENDING");
    const prevReq = els.manualRequestSelect.value;
    if (pending.length === 0) {
      els.manualRequestSelect.innerHTML = '<option value="">No pending requests</option>';
    } else {
      els.manualRequestSelect.innerHTML = pending
        .map(
          (r) =>
            `<option value="${r.request_id}">${r.request_id} (${r.priority}, ${r.package.weight_kg}kg → ${r.zone_id})</option>`
        )
        .join("");
      if (prevReq && pending.some((r) => r.request_id === prevReq)) {
        els.manualRequestSelect.value = prevReq;
      }
    }

    const prevDrone = els.manualDroneSelect.value;
    els.manualDroneSelect.innerHTML = state.drones
      .map(
        (d) =>
          `<option value="${d.drone_id}">${escapeHtml(d.name)} [${d.status}, ${d.battery_pct.toFixed(0)}%, ${d.max_payload_kg}kg]</option>`
      )
      .join("");
    if (prevDrone && state.drones.some((d) => d.drone_id === prevDrone)) {
      els.manualDroneSelect.value = prevDrone;
    }
  }

  function renderRequests(state) {
    const orderRank = { PENDING: 0, IN_FLIGHT: 1, ASSIGNED: 1, COMPLETED: 2, CANCELLED: 3, FAILED: 3 };
    const prioRank = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
    const sorted = [...state.requests].sort((a, b) => {
      const sDiff = (orderRank[a.status] ?? 9) - (orderRank[b.status] ?? 9);
      if (sDiff !== 0) return sDiff;
      return (prioRank[a.priority] ?? 9) - (prioRank[b.priority] ?? 9);
    });

    const zoneNames = Object.fromEntries(state.zones.map((z) => [z.zone_id, z.name]));
    els.requestsCountBadge.textContent = `${sorted.length}`;

    els.requestsList.innerHTML = sorted
      .map((r) => {
        const canModify = r.status === "PENDING" || r.status === "IN_FLIGHT";
        const zName = zoneNames[r.zone_id] || r.zone_id;
        return `
          <div class="req-card status-${r.status}">
            <div class="req-top">
              <span class="req-id">${escapeHtml(r.request_id)} · ${escapeHtml(r.package.supply_type.replaceAll("_", " "))}</span>
              <span class="badge badge-${r.status}">${r.status}</span>
            </div>
            <div class="req-meta">
              <span>${r.package.weight_kg.toFixed(1)} kg</span>
              <span>→ ${escapeHtml(r.zone_id)} (${escapeHtml(zName)})</span>
              ${r.assigned_drone_id ? `<span>Drone: <strong>${escapeHtml(r.assigned_drone_id)}</strong></span>` : ""}
            </div>
            <div class="req-actions">
              <div style="display:flex;align-items:center;gap:6px;">
                <span class="badge badge-${r.priority}">${r.priority}</span>
                ${
                  canModify
                    ? `<select data-priority-req="${r.request_id}" aria-label="Priority for ${r.request_id}">
                        ${["CRITICAL", "HIGH", "MEDIUM", "LOW"]
                          .map((p) => `<option value="${p}" ${p === r.priority ? "selected" : ""}>${p}</option>`)
                          .join("")}
                      </select>`
                    : ""
                }
              </div>
              ${
                canModify
                  ? `<button class="btn btn-danger-xs" data-cancel-req="${r.request_id}" type="button">Cancel</button>`
                  : ""
              }
            </div>
          </div>`;
      })
      .join("");
  }

  function renderZones(state) {
    els.zonesList.innerHTML = state.zones
      .filter((z) => z.zone_type !== "BASE")
      .map((z) => {
        const isNfz = z.zone_type === "NO_FLY";
        return `
          <div class="zone-card ${isNfz ? "no-fly" : ""}">
            <div>
              <div class="zone-title">${escapeHtml(z.name)} <span class="badge badge-neutral">${z.zone_id}</span></div>
              <div class="zone-sub">${z.zone_type} · (${z.location.x}, ${z.location.y}) km · r=${z.radius_km} km</div>
            </div>
            ${
              isNfz
                ? `<button class="btn btn-xs ${z.active ? "btn-danger-xs" : "btn-emerald"}" data-toggle-nfz="${z.zone_id}" data-active="${!z.active}" type="button">
                    ${z.active ? "Deactivate" : "Activate"}
                  </button>`
                : `<select data-weather-zone="${z.zone_id}" aria-label="Weather at ${z.zone_id}">
                    ${["CLEAR", "WINDY", "STORM", "SEVERE"]
                      .map((w) => `<option value="${w}" ${w === z.weather ? "selected" : ""}>${w}</option>`)
                      .join("")}
                  </select>`
            }
          </div>`;
      })
      .join("");
  }

  function renderTelemetry(state) {
    const missionsById = Object.fromEntries(state.missions.map((m) => [m.mission_id, m]));
    els.telemetryBody.innerHTML = state.drones
      .map((d) => {
        const batColor =
          d.battery_pct < 25 ? "#fb7185" : d.battery_pct < 55 ? "#fbbf24" : "#34d399";
        const m = d.active_mission_id ? missionsById[d.active_mission_id] : null;
        const missionText = m ? `${m.mission_id} (${m.leg}) · ETA ${m.eta_ticks}t` : "—";
        const airborne = d.status === "EN_ROUTE" || d.status === "DELIVERING" || d.status === "RETURNING";
        const maint = d.status === "MAINTENANCE";

        return `
          <tr>
            <td>
              <div class="drone-cell">
                <span class="drone-name">${escapeHtml(d.name)}</span>
                <span class="drone-id">${escapeHtml(d.drone_id)} · <span class="badge badge-${d.drone_type}" style="padding:1px 5px;font-size:9px">${d.drone_type}</span></span>
              </div>
            </td>
            <td><span class="badge badge-${d.status}">${d.status}</span></td>
            <td>
              <div class="battery-wrap">
                <div class="battery-bar">
                  <div class="battery-fill" style="width:${d.battery_pct}%;background:${batColor}"></div>
                </div>
                <span class="mono">${d.battery_pct.toFixed(0)}%</span>
              </div>
            </td>
            <td class="mono">${d.current_payload_kg.toFixed(1)} / ${d.max_payload_kg.toFixed(0)} kg</td>
            <td class="mono">${d.estimated_range_km.toFixed(1)} km</td>
            <td class="mono">${escapeHtml(missionText)}</td>
            <td class="mono">(${d.position.x.toFixed(0)}, ${d.position.y.toFixed(0)})</td>
            <td>
              <div class="action-cell">
                <button class="btn btn-xs" data-charge-drone="${d.drone_id}" data-instant="false" ${airborne || maint || d.battery_pct >= 100 ? "disabled" : ""} title="Start tick-by-tick charging">Charge</button>
                <button class="btn btn-xs btn-emerald" data-charge-drone="${d.drone_id}" data-instant="true" ${airborne || maint || d.battery_pct >= 100 ? "disabled" : ""} title="Instant 100% battery swap">Swap 100%</button>
                <button class="btn btn-xs ${maint ? "btn-primary" : ""}" data-maint-drone="${d.drone_id}" ${airborne ? "disabled" : ""}>${maint ? "Restore" : "Maint"}</button>
              </div>
            </td>
          </tr>`;
      })
      .join("");
  }

  function renderLogs(state) {
    const entries = state.logs.filter((entry) =>
      logFilter === "ALL" ? true : entry.severity === logFilter
    );
    if (entries.length === 0) {
      els.auditLogList.innerHTML = '<div class="inspector-muted" style="padding:10px">No matching audit entries.</div>';
      return;
    }
    els.auditLogList.innerHTML = entries
      .map(
        (e) => `
          <div class="log-entry sev-${escapeHtml(e.severity)}">
            <div class="log-head">
              <span class="log-type">${escapeHtml(e.event_type)}</span>
              <span>TICK ${e.tick} · ${escapeHtml(e.log_id)}</span>
            </div>
            <div>${escapeHtml(e.message)}</div>
          </div>`
      )
      .join("");
  }

  async function refreshState() {
    try {
      const state = await api.getState();
      renderAll(state);
    } catch (err) {
      showToast(`Failed to connect to backend API: ${err.message}`, "error");
    }
  }

  function stopPlayback() {
    if (playTimer !== null) {
      clearInterval(playTimer);
      playTimer = null;
    }
    els.playPauseBtn.textContent = "Play";
    els.playPauseBtn.classList.remove("playing");
  }

  // --- Event Listeners ---

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  document.querySelectorAll("#logFilters .filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#logFilters .filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      logFilter = pill.dataset.sev;
      if (appState) renderLogs(appState);
    });
  });

  els.strategySelect.addEventListener("change", async () => {
    try {
      const res = await api.setStrategy(els.strategySelect.value);
      showToast(`Dispatch strategy switched to ${res.name}.`, "info");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.autoDispatchBtn.addEventListener("click", async () => {
    try {
      const res = await api.autoDispatch(els.strategySelect.value);
      const okCount = res.dispatched.length;
      const skipCount = res.unassigned.length;
      if (okCount > 0) {
        showToast(
          `Dispatched ${okCount} mission(s) via ${res.strategy}` +
            (skipCount ? ` (${skipCount} unassigned — check Audit Log).` : "."),
          skipCount ? "warning" : "success"
        );
      } else {
        showToast(`0 missions dispatched (${skipCount} pending could not be assigned).`, "warning");
      }
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.stepBtn.addEventListener("click", async () => {
    try {
      const res = await api.stepSimulation(1);
      if (res.completed_deliveries.length > 0) {
        showToast(`Delivered: ${res.completed_deliveries.join(", ")}`, "success");
      }
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.playPauseBtn.addEventListener("click", () => {
    if (playTimer !== null) {
      stopPlayback();
      return;
    }
    els.playPauseBtn.textContent = "Pause";
    els.playPauseBtn.classList.add("playing");
    playTimer = setInterval(async () => {
      try {
        const res = await api.stepSimulation(1);
        if (res.completed_deliveries.length > 0) {
          showToast(`Delivered: ${res.completed_deliveries.join(", ")}`, "success");
        }
        await refreshState();
      } catch (err) {
        stopPlayback();
        showToast(`Simulation paused: ${err.message}`, "error");
      }
    }, 1400);
  });

  els.resetBtn.addEventListener("click", async () => {
    stopPlayback();
    try {
      const state = await api.resetScenario();
      renderAll(state);
      showToast("Cascadia Bay disaster scenario reset.", "info");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.manualAssignForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const request_id = els.manualRequestSelect.value;
    const drone_id = els.manualDroneSelect.value;
    if (!request_id || !drone_id) {
      showToast("Select both a pending request and a drone.", "warning");
      return;
    }
    try {
      const mission = await api.manualAssign(request_id, drone_id);
      showToast(
        `Assigned ${drone_id} to ${request_id} (${mission.mission_id}, ETA ${mission.eta_ticks}t).`,
        "success"
      );
      await refreshState();
    } catch (err) {
      showToast(`[${err.code || "BLOCKED"}] ${err.message}`, "error");
    }
  });

  els.newRequestForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const req = await api.createRequest({
        zone_id: els.reqZoneSelect.value,
        supply_type: els.reqSupplySelect.value,
        weight_kg: parseFloat(els.reqWeightInput.value),
        priority: els.reqPrioritySelect.value,
        notes: els.reqNotesInput.value.trim(),
      });
      els.reqNotesInput.value = "";
      showToast(`Created request ${req.request_id} (${req.priority}, ${req.package.weight_kg} kg).`, "success");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.droneTypeSelect.addEventListener("change", renderSpecPreview);
  els.droneBatteryInput.addEventListener("input", () => {
    els.droneBatteryPreview.textContent = `${els.droneBatteryInput.value}%`;
  });

  els.newDroneForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      const drone = await api.registerDrone({
        name: els.droneNameInput.value.trim(),
        drone_type: els.droneTypeSelect.value,
        home_base_id: els.droneBaseSelect.value,
        battery_pct: parseFloat(els.droneBatteryInput.value),
      });
      els.droneNameInput.value = "";
      showToast(`Registered ${drone.name} (${drone.drone_id}).`, "success");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Delegated listeners for dynamic lists/tables
  els.requestsList.addEventListener("change", async (ev) => {
    const reqId = ev.target.dataset.priorityReq;
    if (!reqId) return;
    try {
      await api.updatePriority(reqId, ev.target.value);
      showToast(`Updated ${reqId} priority to ${ev.target.value}.`, "info");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
      await refreshState();
    }
  });

  els.requestsList.addEventListener("click", async (ev) => {
    const reqId = ev.target.dataset.cancelReq;
    if (!reqId) return;
    try {
      await api.cancelRequest(reqId);
      showToast(`Cancelled request ${reqId}.`, "warning");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.zonesList.addEventListener("change", async (ev) => {
    const zoneId = ev.target.dataset.weatherZone;
    if (!zoneId) return;
    try {
      await api.updateZone(zoneId, { weather: ev.target.value });
      showToast(`${zoneId} weather updated to ${ev.target.value}.`, "info");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.zonesList.addEventListener("click", async (ev) => {
    const zoneId = ev.target.dataset.toggleNfz;
    if (!zoneId) return;
    const active = ev.target.dataset.active === "true";
    try {
      await api.updateZone(zoneId, { active });
      showToast(`${zoneId} ${active ? "activated" : "deactivated"}.`, active ? "warning" : "success");
      await refreshState();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.telemetryBody.addEventListener("click", async (ev) => {
    const chargeId = ev.target.dataset.chargeDrone;
    if (chargeId) {
      const instant = ev.target.dataset.instant === "true";
      try {
        await api.rechargeDrone(chargeId, instant);
        showToast(instant ? `${chargeId} swapped to 100% battery.` : `${chargeId} placed on charge.`, "success");
        await refreshState();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }

    const maintId = ev.target.dataset.maintDrone;
    if (maintId) {
      try {
        const d = await api.toggleMaintenance(maintId);
        showToast(`${d.name} is now ${d.status}.`, "warning");
        await refreshState();
      } catch (err) {
        showToast(err.message, "error");
      }
    }
  });

  // Boot
  renderSpecPreview();
  refreshState();
})();
