/* API client wrapper for the Disaster-Relief Drone Dispatcher backend. */

(function () {
  const defaultOrigin =
    window.location.port === "8000" || window.location.protocol.startsWith("http") && window.location.port === ""
      ? window.location.origin
      : "http://127.0.0.1:8000";

  const API_BASE =
    window.location.protocol === "file:"
      ? "http://127.0.0.1:8000"
      : window.location.port === "8000"
      ? window.location.origin
      : defaultOrigin;

  async function request(path, options = {}) {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });

    const contentType = res.headers.get("content-type") || "";
    const body = contentType.includes("application/json") ? await res.json() : await res.text();

    if (!res.ok) {
      const detail =
        typeof body === "object" && body !== null
          ? body.detail || body.message || JSON.stringify(body)
          : String(body);
      const err = new Error(detail);
      err.status = res.status;
      err.code = typeof body === "object" && body !== null ? body.error_code : "HTTP_ERROR";
      throw err;
    }
    return body;
  }

  window.DispatcherAPI = {
    getState: () => request("/api/state"),
    setStrategy: (key) => request(`/api/strategies/${encodeURIComponent(key)}`, { method: "PUT" }),
    autoDispatch: (strategy) =>
      request("/api/dispatch/auto", {
        method: "POST",
        body: JSON.stringify(strategy ? { strategy } : {}),
      }),
    manualAssign: (request_id, drone_id) =>
      request("/api/dispatch/manual", {
        method: "POST",
        body: JSON.stringify({ request_id, drone_id }),
      }),
    stepSimulation: (steps = 1) =>
      request("/api/simulation/step", {
        method: "POST",
        body: JSON.stringify({ steps }),
      }),
    registerDrone: (payload) =>
      request("/api/drones", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    rechargeDrone: (droneId, instant = false) =>
      request(`/api/drones/${encodeURIComponent(droneId)}/recharge`, {
        method: "POST",
        body: JSON.stringify({ instant }),
      }),
    toggleMaintenance: (droneId) =>
      request(`/api/drones/${encodeURIComponent(droneId)}/maintenance`, {
        method: "POST",
      }),
    createRequest: (payload) =>
      request("/api/requests", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    updatePriority: (requestId, priority) =>
      request(`/api/requests/${encodeURIComponent(requestId)}/priority`, {
        method: "PATCH",
        body: JSON.stringify({ priority }),
      }),
    cancelRequest: (requestId) =>
      request(`/api/requests/${encodeURIComponent(requestId)}/cancel`, {
        method: "POST",
      }),
    updateZone: (zoneId, payload) =>
      request(`/api/zones/${encodeURIComponent(zoneId)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    resetScenario: () => request("/api/reset", { method: "POST" }),
  };
})();
