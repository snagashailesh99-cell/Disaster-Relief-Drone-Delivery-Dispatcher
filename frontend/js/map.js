/* High-DPI interactive 2D tactical grid canvas renderer. */

(function () {
  const WEATHER_COLORS = {
    CLEAR: "#34d399",
    WINDY: "#fbbf24",
    STORM: "#fb7185",
    SEVERE: "#f43f5e",
  };

  class TacticalMap {
    constructor(canvas, tooltipEl, onSelect) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.tooltip = tooltipEl;
      this.onSelect = onSelect;
      this.state = null;
      this.selected = null; // { kind: 'zone'|'drone', id: string }
      this.hitTargets = [];
      this.pad = 36;
      this.width = 760;
      this.height = 500;
      this.rafId = null;
      this.phase = 0;

      this._handleResize = this._handleResize.bind(this);
      this._handleMouseMove = this._handleMouseMove.bind(this);
      this._handleClick = this._handleClick.bind(this);
      this._handleMouseLeave = this._handleMouseLeave.bind(this);
      this._renderLoop = this._renderLoop.bind(this);

      window.addEventListener("resize", this._handleResize);
      canvas.addEventListener("mousemove", this._handleMouseMove);
      canvas.addEventListener("click", this._handleClick);
      canvas.addEventListener("mouseleave", this._handleMouseLeave);

      this._handleResize();
      this.rafId = requestAnimationFrame(this._renderLoop);
    }

    setState(state) {
      this.state = state;
    }

    _handleResize() {
      const rect = this.canvas.parentElement.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      this.width = Math.max(320, Math.floor(rect.width));
      this.height = Math.max(440, Math.floor(rect.height));
      this.canvas.width = Math.floor(this.width * dpr);
      this.canvas.height = Math.floor(this.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    _toCanvas(x, y) {
      const plotW = this.width - this.pad * 2;
      const plotH = this.height - this.pad * 2;
      return {
        cx: this.pad + (x / 100) * plotW,
        cy: this.pad + ((100 - y) / 100) * plotH,
      };
    }

    _kmToPx(radiusKm) {
      const plotW = this.width - this.pad * 2;
      const plotH = this.height - this.pad * 2;
      return (radiusKm / 100) * Math.min(plotW, plotH);
    }

    _renderLoop(ts) {
      this.phase = ts * 0.001;
      this.draw();
      this.rafId = requestAnimationFrame(this._renderLoop);
    }

    draw() {
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.width, this.height);
      this.hitTargets = [];

      // Background radial glow
      const bg = ctx.createRadialGradient(
        this.width * 0.5,
        this.height * 0.5,
        40,
        this.width * 0.5,
        this.height * 0.5,
        Math.max(this.width, this.height) * 0.65
      );
      bg.addColorStop(0, "#0b1426");
      bg.addColorStop(1, "#050912");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, this.width, this.height);

      this._drawGrid(ctx);
      if (!this.state) return;

      const zonesById = {};
      for (const z of this.state.zones) zonesById[z.zone_id] = z;

      // 1. No-fly hazard corridors
      for (const z of this.state.zones) {
        if (z.zone_type === "NO_FLY") this._drawNoFlyZone(ctx, z);
      }

      // 2. Active mission trajectories
      for (const m of this.state.missions) {
        if (m.status === "IN_FLIGHT") {
          const drone = this.state.drones.find((d) => d.drone_id === m.drone_id);
          if (drone) this._drawMissionPath(ctx, m, drone, zonesById);
        }
      }

      // 3. Bases & drop zones
      for (const z of this.state.zones) {
        if (z.zone_type === "BASE") this._drawBase(ctx, z);
        if (z.zone_type === "DROP_ZONE") this._drawDropZone(ctx, z);
      }

      // 4. Drones (offset overlapping parked drones gently so all remain visible)
      const groupedCounts = {};
      for (const d of this.state.drones) {
        const key = `${Math.round(d.position.x)},${Math.round(d.position.y)}`;
        const idx = groupedCounts[key] || 0;
        groupedCounts[key] = idx + 1;
        this._drawDrone(ctx, d, idx, zonesById);
      }
    }

    _drawGrid(ctx) {
      const plotW = this.width - this.pad * 2;
      const plotH = this.height - this.pad * 2;
      ctx.save();
      ctx.strokeStyle = "rgba(148, 163, 184, 0.09)";
      ctx.lineWidth = 1;
      ctx.font = "10px 'JetBrains Mono', monospace";
      ctx.fillStyle = "rgba(148, 163, 184, 0.48)";

      for (let i = 0; i <= 100; i += 10) {
        const { cx } = this._toCanvas(i, 0);
        const { cy } = this._toCanvas(0, i);

        ctx.beginPath();
        ctx.moveTo(cx, this.pad);
        ctx.lineTo(cx, this.pad + plotH);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(this.pad, cy);
        ctx.lineTo(this.pad + plotW, cy);
        ctx.stroke();

        if (i % 20 === 0) {
          ctx.textAlign = "center";
          ctx.fillText(`${i}`, cx, this.pad + plotH + 16);
          ctx.textAlign = "right";
          ctx.fillText(`${i}`, this.pad - 8, cy + 3);
        }
      }

      // Outer border
      ctx.strokeStyle = "rgba(56, 189, 248, 0.22)";
      ctx.strokeRect(this.pad, this.pad, plotW, plotH);

      ctx.fillStyle = "rgba(148, 163, 184, 0.4)";
      ctx.textAlign = "center";
      ctx.fillText("EASTING (km)", this.pad + plotW / 2, this.height - 6);
      ctx.restore();
    }

    _drawNoFlyZone(ctx, zone) {
      const { cx, cy } = this._toCanvas(zone.location.x, zone.location.y);
      const r = this._kmToPx(zone.radius_km);
      const pulse = zone.active ? 0.5 + 0.5 * Math.sin(this.phase * 2.2) : 0;

      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fillStyle = zone.active
        ? `rgba(244, 63, 94, ${0.12 + pulse * 0.06})`
        : "rgba(148, 163, 184, 0.05)";
      ctx.fill();

      ctx.setLineDash([6, 5]);
      ctx.lineWidth = zone.active ? 1.8 : 1;
      ctx.strokeStyle = zone.active ? "rgba(251, 113, 133, 0.85)" : "rgba(148, 163, 184, 0.35)";
      ctx.stroke();
      ctx.setLineDash([]);

      // Diagonal hazard crosshatch inside active NFZ
      if (zone.active) {
        ctx.clip();
        ctx.strokeStyle = "rgba(251, 113, 133, 0.14)";
        ctx.lineWidth = 1;
        for (let offset = -r * 2; offset < r * 2; offset += 11) {
          ctx.beginPath();
          ctx.moveTo(cx + offset - r, cy + r);
          ctx.lineTo(cx + offset + r, cy - r);
          ctx.stroke();
        }
      }
      ctx.restore();

      // Label
      ctx.save();
      ctx.font = "600 10px 'JetBrains Mono', monospace";
      ctx.textAlign = "center";
      ctx.fillStyle = zone.active ? "#fda4af" : "rgba(148,163,184,0.6)";
      ctx.fillText(zone.active ? `NFZ: ${zone.zone_id}` : `${zone.zone_id} (OFF)`, cx, cy + 3);
      ctx.restore();

      this.hitTargets.push({ kind: "zone", item: zone, x: cx, y: cy, r: Math.max(14, r) });
    }

    _drawBase(ctx, zone) {
      const { cx, cy } = this._toCanvas(zone.location.x, zone.location.y);
      const isSelected = this.selected && this.selected.kind === "zone" && this.selected.id === zone.zone_id;

      ctx.save();
      // Hexagon pad
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const angle = (Math.PI / 3) * i - Math.PI / 6;
        const px = cx + Math.cos(angle) * 14;
        const py = cy + Math.sin(angle) * 14;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.fillStyle = "rgba(56, 189, 248, 0.22)";
      ctx.strokeStyle = isSelected ? "#f8fafc" : "#38bdf8";
      ctx.lineWidth = isSelected ? 2.5 : 1.8;
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#e0f2fe";
      ctx.font = "700 10px 'JetBrains Mono', monospace";
      ctx.textAlign = "center";
      ctx.fillText("H", cx, cy + 3.5);

      ctx.fillStyle = "#7dd3fc";
      ctx.font = "600 10.5px 'Inter', sans-serif";
      ctx.fillText(zone.name, cx, cy + 26);
      ctx.restore();

      this.hitTargets.push({ kind: "zone", item: zone, x: cx, y: cy, r: 18 });
    }

    _drawDropZone(ctx, zone) {
      const { cx, cy } = this._toCanvas(zone.location.x, zone.location.y);
      const pending = this.state.requests.filter(
        (r) => r.zone_id === zone.zone_id && r.status === "PENDING"
      );
      const hasCritical = pending.some((r) => r.priority === "CRITICAL");
      const weatherColor = WEATHER_COLORS[zone.weather] || "#fbbf24";
      const isSelected = this.selected && this.selected.kind === "zone" && this.selected.id === zone.zone_id;

      ctx.save();
      if (pending.length > 0) {
        const ringPulse = (this.phase * (hasCritical ? 1.6 : 0.9)) % 1;
        const ringR = 11 + ringPulse * 18;
        ctx.beginPath();
        ctx.arc(cx, cy, ringR, 0, Math.PI * 2);
        ctx.strokeStyle = hasCritical
          ? `rgba(251, 113, 133, ${(1 - ringPulse) * 0.85})`
          : `rgba(251, 191, 36, ${(1 - ringPulse) * 0.7})`;
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      // Main marker
      ctx.beginPath();
      ctx.arc(cx, cy, 8, 0, Math.PI * 2);
      ctx.fillStyle = pending.length > 0 ? "rgba(251, 191, 36, 0.25)" : "rgba(52, 211, 153, 0.16)";
      ctx.strokeStyle = isSelected ? "#f8fafc" : weatherColor;
      ctx.lineWidth = isSelected ? 2.5 : 2;
      ctx.fill();
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(cx, cy, 2.8, 0, Math.PI * 2);
      ctx.fillStyle = weatherColor;
      ctx.fill();

      // Label + weather pill
      ctx.font = "600 10.5px 'Inter', sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = "#e2e8f0";
      ctx.fillText(zone.zone_id, cx, cy - 13);

      ctx.font = "500 9.5px 'JetBrains Mono', monospace";
      ctx.fillStyle = weatherColor;
      ctx.fillText(zone.weather, cx, cy + 20);
      ctx.restore();

      this.hitTargets.push({ kind: "zone", item: zone, x: cx, y: cy, r: 16 });
    }

    _drawMissionPath(ctx, mission, drone, zonesById) {
      const returning = mission.leg === "RETURNING" || drone.status === "RETURNING";
      const target = returning
        ? (zonesById[drone.home_base_id] ? zonesById[drone.home_base_id].location : mission.origin)
        : mission.destination;

      const start = this._toCanvas(drone.position.x, drone.position.y);
      const end = this._toCanvas(target.x, target.y);

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(start.cx, start.cy);
      ctx.lineTo(end.cx, end.cy);
      ctx.setLineDash([7, 6]);
      ctx.lineDashOffset = -this.phase * 22;
      ctx.lineWidth = 2;
      ctx.strokeStyle = returning ? "rgba(52, 211, 153, 0.78)" : "rgba(96, 165, 250, 0.85)";
      ctx.stroke();
      ctx.restore();
    }

    _drawDrone(ctx, drone, stackIndex, zonesById) {
      const basePt = this._toCanvas(drone.position.x, drone.position.y);
      const angleOffset = (stackIndex * 2 * Math.PI) / 3 - Math.PI / 2;
      const spread = drone.status === "EN_ROUTE" || drone.status === "RETURNING" ? 0 : stackIndex > 0 ? 18 : 13;
      const cx = basePt.cx + (spread ? Math.cos(angleOffset) * spread : 0);
      const cy = basePt.cy + (spread ? Math.sin(angleOffset) * spread : 0);

      // Compute heading toward mission target if flying
      let heading = 0;
      if (drone.active_mission_id) {
        const m = this.state.missions.find((x) => x.mission_id === drone.active_mission_id);
        if (m) {
          const dest =
            drone.status === "RETURNING"
              ? (zonesById[drone.home_base_id]?.location || m.origin)
              : m.destination;
          const destPt = this._toCanvas(dest.x, dest.y);
          heading = Math.atan2(destPt.cy - basePt.cy, destPt.cx - basePt.cx);
        }
      }

      const colorMap = {
        AVAILABLE: "#34d399",
        EN_ROUTE: "#38bdf8",
        DELIVERING: "#fbbf24",
        RETURNING: "#a78bfa",
        CHARGING: "#fbbf24",
        MAINTENANCE: "#fb7185",
      };
      const color = colorMap[drone.status] || "#e2e8f0";
      const isSelected = this.selected && this.selected.kind === "drone" && this.selected.id === drone.drone_id;

      ctx.save();
      ctx.translate(cx, cy);

      if (isSelected) {
        ctx.beginPath();
        ctx.arc(0, 0, 14, 0, Math.PI * 2);
        ctx.strokeStyle = "#f8fafc";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }

      ctx.rotate(heading);
      ctx.fillStyle = color;
      ctx.strokeStyle = "#060a12";
      ctx.lineWidth = 1.2;

      // Distinct silhouette per concrete Drone subclass
      if (drone.drone_type === "FIXED_WING") {
        ctx.beginPath();
        ctx.moveTo(10, 0);
        ctx.lineTo(-5, -8);
        ctx.lineTo(-2, 0);
        ctx.lineTo(-5, 8);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      } else if (drone.drone_type === "HEAVY_LIFT") {
        ctx.fillRect(-6, -6, 12, 12);
        ctx.strokeRect(-6, -6, 12, 12);
        ctx.beginPath();
        ctx.arc(-6, -6, 3, 0, Math.PI * 2);
        ctx.arc(6, -6, 3, 0, Math.PI * 2);
        ctx.arc(-6, 6, 3, 0, Math.PI * 2);
        ctx.arc(6, 6, 3, 0, Math.PI * 2);
        ctx.fill();
      } else {
        // Multi-rotor quad X
        ctx.beginPath();
        ctx.moveTo(-6, -6);
        ctx.lineTo(6, 6);
        ctx.moveTo(6, -6);
        ctx.lineTo(-6, 6);
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.2;
        ctx.stroke();
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(0, 0, 3.6, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // Flying mini label & battery bar
      if (drone.status === "EN_ROUTE" || drone.status === "RETURNING") {
        ctx.save();
        ctx.font = "600 9.5px 'JetBrains Mono', monospace";
        ctx.textAlign = "center";
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(drone.name, cx, cy - 13);

        const barW = 28;
        ctx.fillStyle = "rgba(15,23,42,0.85)";
        ctx.fillRect(cx - barW / 2, cy + 11, barW, 4);
        ctx.fillStyle = drone.battery_pct < 30 ? "#fb7185" : drone.battery_pct < 60 ? "#fbbf24" : "#34d399";
        ctx.fillRect(cx - barW / 2, cy + 11, (barW * drone.battery_pct) / 100, 4);
        ctx.restore();
      }

      this.hitTargets.push({ kind: "drone", item: drone, x: cx, y: cy, r: 12 });
    }

    _pickTarget(clientX, clientY) {
      const rect = this.canvas.getBoundingClientRect();
      const mx = clientX - rect.left;
      const my = clientY - rect.top;
      // Iterate backwards so drones drawn last win over zones underneath
      for (let i = this.hitTargets.length - 1; i >= 0; i--) {
        const t = this.hitTargets[i];
        if (Math.hypot(mx - t.x, my - t.y) <= t.r) {
          return { target: t, mx, my };
        }
      }
      return null;
    }

    _handleMouseMove(ev) {
      const hit = this._pickTarget(ev.clientX, ev.clientY);
      if (!hit) {
        this.tooltip.classList.add("hidden");
        return;
      }
      const { target, mx, my } = hit;
      if (target.kind === "drone") {
        const d = target.item;
        this.tooltip.innerHTML =
          `<strong>${d.name} (${d.drone_id})</strong>` +
          `<div>${d.drone_type} · ${d.status}</div>` +
          `<div>Battery: ${d.battery_pct.toFixed(1)}% · Load: ${d.current_payload_kg}/${d.max_payload_kg} kg</div>` +
          `<div>Pos: (${d.position.x.toFixed(1)}, ${d.position.y.toFixed(1)}) km</div>`;
      } else {
        const z = target.item;
        this.tooltip.innerHTML =
          `<strong>${z.name} (${z.zone_id})</strong>` +
          `<div>${z.zone_type} · Weather: ${z.weather}</div>` +
          `<div>Coords: (${z.location.x}, ${z.location.y}) km · r=${z.radius_km} km</div>`;
      }
      this.tooltip.style.left = `${Math.min(this.width - 230, mx + 14)}px`;
      this.tooltip.style.top = `${Math.max(10, my - 10)}px`;
      this.tooltip.classList.remove("hidden");
    }

    _handleMouseLeave() {
      this.tooltip.classList.add("hidden");
    }

    _handleClick(ev) {
      const hit = this._pickTarget(ev.clientX, ev.clientY);
      if (!hit) {
        this.selected = null;
        if (this.onSelect) this.onSelect(null);
        return;
      }
      const id = hit.target.kind === "drone" ? hit.target.item.drone_id : hit.target.item.zone_id;
      this.selected = { kind: hit.target.kind, id };
      if (this.onSelect) this.onSelect(hit.target);
    }
  }

  window.TacticalMap = TacticalMap;
})();
