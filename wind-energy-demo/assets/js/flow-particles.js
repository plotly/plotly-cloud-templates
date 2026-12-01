/* Flow particles + stress pulses for the Grid Flows map.

   Plotly draws the map (go.Scattermap traces on MapLibre). The motion is drawn here on
   a transparent <canvas> overlay inside the map's canvas container, positioned each
   frame with map.project(), so it follows pan, zoom and pitch.

   Why a canvas and not a MapLibre GeoJSON layer: plotly.js resolves every map update
   only on a render where map.loaded() is true (resolveOnRender). Calling
   source.setData() every frame keeps a source permanently "loading", so Plotly's
   promise never resolves and dcc.Graph stops applying Patches. A canvas never touches
   the map's sources, so playback and the animation stay independent.

     * particles — dots travel along each interchange arc in the direction power
                   flowed this hour; more dots and faster for more MW
     * pulses    — expanding rings on grid operators serving >5% below forecast

   Input is `layout.meta` on the figure, which the server Patches every hour:
     meta.arcs   [[lon[], lat[], cum[]], ...]   arc geometry, sent once per event
     meta.flows  [MW | null, ...]                this hour, + = arc start -> end
     meta.stress [[lon, lat, sizePx], ...]       stressed nodes this hour
     meta.accent particle colour                                                   */
(() => {
  const GRAPH_ID = "flow-map";
  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const K = Math.cos((38 * Math.PI) / 180);
  const ALERT = "194, 65, 12"; // --alert, as rgb for alpha

  let cache = { event: null, arcs: [], flowsRef: null, params: [], phases: [] };
  let overlay = null; // { canvas, ctx, map }
  let last = performance.now();

  function graphDiv() {
    const host = document.getElementById(GRAPH_ID);
    return host ? host.querySelector(".js-plotly-plot") : null;
  }

  function mapOf(gd) {
    return gd?._fullLayout?.map?._subplot?.map || null;
  }

  function ensureOverlay(map) {
    if (overlay && overlay.map === map && overlay.canvas.isConnected) return overlay;
    overlay?.canvas.remove();
    const canvas = document.createElement("canvas");
    canvas.className = "griddesk-flow-overlay";
    Object.assign(canvas.style, { position: "absolute", left: "0", top: "0", pointerEvents: "none" });
    map.getCanvasContainer().appendChild(canvas);
    overlay = { canvas, ctx: canvas.getContext("2d"), map };
    return overlay;
  }

  function sizeCanvas(o) {
    const gl = o.map.getCanvas();
    const w = gl.clientWidth;
    const h = gl.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    if (o.canvas.width !== Math.round(w * dpr) || o.canvas.height !== Math.round(h * dpr)) {
      o.canvas.width = Math.round(w * dpr);
      o.canvas.height = Math.round(h * dpr);
      o.canvas.style.width = `${w}px`;
      o.canvas.style.height = `${h}px`;
    }
    o.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return [w, h];
  }

  function prepArcs(arcs) {
    return arcs.map(([lon, lat, cum]) => {
      let len = 0;
      for (let k = 1; k < lon.length; k++) len += Math.hypot((lon[k] - lon[k - 1]) * K, lat[k] - lat[k - 1]);
      return { lon, lat, cum, len: Math.max(len, 0.3) };
    });
  }

  function paramsFor(arcs, flows) {
    return arcs.map((a, j) => {
      const f = flows[j];
      if (f == null || Math.abs(f) < 30) return { n: 0 };
      const frac = Math.min(Math.abs(f) / 4000, 1);
      return {
        n: Math.max(1, Math.min(7, Math.round(Math.sqrt(Math.abs(f)) / 9))),
        rate: (0.9 + 3.1 * frac) / a.len, // arc-fractions per second
        dir: f >= 0 ? 1 : -1,
        r: 2.0 + 1.8 * frac,
      };
    });
  }

  function pointAt(a, t) {
    const { lon, lat, cum } = a;
    let k = 1;
    while (k < cum.length - 1 && cum[k] < t) k++;
    const t0 = cum[k - 1];
    const u = (t - t0) / (cum[k] - t0 || 1);
    return [lon[k - 1] + (lon[k] - lon[k - 1]) * u, lat[k - 1] + (lat[k] - lat[k - 1]) * u];
  }

  function frame(now) {
    const dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    requestAnimationFrame(frame);

    const gd = graphDiv();
    const map = mapOf(gd);
    const meta = gd?.layout?.meta;
    if (!gd || !map || !meta || !meta.arcs || gd.offsetParent === null || document.hidden) return;

    const o = ensureOverlay(map);
    const [w, h] = sizeCanvas(o);
    const ctx = o.ctx;
    ctx.clearRect(0, 0, w, h);

    if (cache.event !== meta.event || cache.arcs.length !== meta.arcs.length) {
      cache = { event: meta.event, arcs: prepArcs(meta.arcs), flowsRef: null, params: [], phases: [] };
      cache.phases = cache.arcs.map(() => Math.random());
    }
    if (cache.flowsRef !== meta.flows) {
      cache.flowsRef = meta.flows;
      cache.params = paramsFor(cache.arcs, meta.flows || []);
    }

    // stress pulses (under the particles)
    const pulse = reduceMotion ? 0.45 : (now / 1600) % 1;
    for (const [lon, lat, size] of meta.stress || []) {
      const p = map.project([lon, lat]);
      ctx.beginPath();
      ctx.arc(p.x, p.y, size / 2 + 3 + 16 * pulse, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(${ALERT}, ${0.85 * (1 - pulse)})`;
      ctx.lineWidth = 2;
      ctx.stroke();
    }

    // particles
    const accent = meta.accent || "#d48552";
    cache.arcs.forEach((a, j) => {
      const prm = cache.params[j];
      if (!prm || !prm.n) return;
      if (!reduceMotion) cache.phases[j] = (cache.phases[j] + prm.rate * dt) % 1;
      for (let q = 0; q < prm.n; q++) {
        let t = (cache.phases[j] + q / prm.n) % 1;
        if (prm.dir < 0) t = 1 - t;
        const p = map.project(pointAt(a, t));
        if (p.x < -10 || p.y < -10 || p.x > w + 10 || p.y > h + 10) continue;
        // fade in/out near the ends so dots emerge from (and sink into) the nodes and stay off their labels
        const edge = Math.min(t, 1 - t);
        ctx.globalAlpha = edge >= 0.12 ? 1 : Math.max(edge / 0.12, 0) ** 1.5;
        ctx.beginPath(); // soft glow
        ctx.arc(p.x, p.y, prm.r * 2.3, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(212, 133, 82, 0.16)";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(p.x, p.y, prm.r, 0, Math.PI * 2);
        ctx.fillStyle = accent;
        ctx.fill();
        ctx.lineWidth = 0.9;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.95)";
        ctx.stroke();
      }
    });
    ctx.globalAlpha = 1;
  }

  requestAnimationFrame(frame);
})();
