/* Event + hour selection and playback, in the browser (namespace "time").

   Same contract as the wildfire app's day.js: `setTime` is the ONLY writer of the
   `selection` store ({event, i}). Every control that moves time (event switch,
   slider, prev/next, play-from-end, the interval tick, a click on a chart via the
   `jump` store) is an Input here, so they can never disagree, and stepping is pure
   index arithmetic with no server round trip.

   Backpressure: the map / quiver callbacks hold `busy-map` / `busy-wind` true while
   they run; a tick that arrives meanwhile is skipped instead of queueing another hour.

   `meta` is the static `time-meta` store: per event {n, x, labels, marks, featured}. */
(() => {
  const N_OUT = 7;

  function setTime(eventVal, slider, _prev, _next, _play, _tick, jump, sel, busyMap, busyWind, meta) {
    const dc = window.dash_clientside;
    const nu = dc.no_update;
    const trigger = dc.callback_context.triggered_id;
    const cur = sel || { event: eventVal, i: 0 };
    const ev = trigger === "event" ? eventVal : cur.event;
    const m = meta[ev];
    const last = m.n - 1;
    let i = Math.min(Math.max(cur.i ?? 0, 0), last);
    let stop = true; // any manual move pauses playback

    if (!trigger) {
      // initial render: paint the controls from the stored selection
      return [nu, ev, i, last, m.marks, label(m, i), nu];
    }
    if (trigger === "event") {
      i = m.featured;
    } else if (trigger === "hour-slider") {
      if (slider == null || Math.trunc(slider) === i) return Array(N_OUT).fill(nu);
      i = Math.min(Math.max(Math.trunc(slider), 0), last);
    } else if (trigger === "prev-btn") {
      i = Math.max(i - 1, 0);
    } else if (trigger === "next-btn") {
      i = Math.min(i + 1, last);
    } else if (trigger === "play-btn") {
      if (i < last) return Array(N_OUT).fill(nu); // toggle_playback starts/pauses
      i = 0; // play from the end -> rewind and keep playing
      stop = false;
    } else if (trigger === "jump") {
      if (!jump || jump.i == null) return Array(N_OUT).fill(nu);
      i = Math.min(Math.max(jump.i, 0), last);
    } else {
      // playback-interval tick
      if (busyMap || busyWind) return Array(N_OUT).fill(nu);
      if (i >= last) return [nu, nu, nu, nu, nu, nu, true];
      i += 1;
      stop = i >= last;
    }
    const eventChanged = ev !== cur.event;
    return [
      { event: ev, i },
      eventChanged ? ev : nu,
      i,
      eventChanged ? last : nu,
      eventChanged ? m.marks : nu,
      label(m, i),
      stop ? true : nu,
    ];
  }

  function label(m, i) {
    const cut = m.labels[i].lastIndexOf(", ");
    const day = m.labels[i].slice(0, cut);
    const time = m.labels[i].slice(cut + 2);
    return [
      { type: "Span", namespace: "dash_html_components", props: { children: day, className: "hl-day" } },
      { type: "Span", namespace: "dash_html_components", props: { children: time, className: "hl-time" } },
    ];
  }

  /** Move the peach cursor line (shape 0) on a time-series chart, without a server call. */
  function cursor(sel, meta) {
    if (!sel) return window.dash_clientside.no_update;
    const x = meta[sel.event].x[sel.i];
    return new window.dash_clientside.Patch().assign(["layout", "shapes", 0, "x0"], x).assign(["layout", "shapes", 0, "x1"], x).build();
  }

  /** A click on a time-series chart (anywhere, thanks to clickanywhere) -> nearest hour. */
  function jumpFromClick(click, sel, meta) {
    const nu = window.dash_clientside.no_update;
    if (!click || !sel) return nu;
    const x = (click.xvals && click.xvals[0]) ?? click.points?.[0]?.x;
    if (x == null) return nu;
    const xs = meta[sel.event].x;
    const t = new Date(String(x).replace(" ", "T")).getTime();
    let best = 0;
    let bestD = Infinity;
    for (let k = 0; k < xs.length; k++) {
      const d = Math.abs(new Date(xs[k].replace(" ", "T")).getTime() - t);
      if (d < bestD) {
        bestD = d;
        best = k;
      }
    }
    return { i: best, at: Date.now() };
  }

  /** Map click on a grid-operator node -> selected BA. */
  function pickBa(click, current, nodeCurves) {
    const nu = window.dash_clientside.no_update;
    const p = click?.points?.[0];
    if (!p || !(nodeCurves || []).includes(p.curveNumber)) return nu; // plants / links aren't selectable
    const code = p.customdata?.[0];
    if (!code || code === current) return nu;
    return code;
  }

  window.dash_clientside = Object.assign({}, window.dash_clientside, {
    time: { setTime, cursor, jumpFromClick, pickBa },
  });
})();
