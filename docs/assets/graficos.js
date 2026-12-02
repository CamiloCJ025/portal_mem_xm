/* Gráficos SVG sin dependencias externas: líneas, barras (agrupadas, apiladas, con línea en eje secundario)
   y barras horizontales en HTML. Números en formato colombiano. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const tooltip = () => document.getElementById("tooltip");
  const nf = (d) => new Intl.NumberFormat("es-CO", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmt = (v, d = 0, suf = "") => (v === null || v === undefined || Number.isNaN(v) ? "sin dato" : nf(d).format(v) + suf);
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

  function el(tag, attrs, padre) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (padre) padre.appendChild(n);
    return n;
  }

  function escala(min, max, n = 5) {
    if (min === max) { max = min + 1; }
    const paso0 = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(paso0)));
    const paso = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((p) => p >= paso0);
    const a = Math.floor(min / paso) * paso, b = Math.ceil(max / paso) * paso;
    const ticks = [];
    for (let v = a; v <= b + paso / 2; v += paso) ticks.push(+v.toFixed(10));
    return { min: a, max: b, ticks };
  }

  function leyenda(cont, series) {
    const ul = document.createElement("ul");
    ul.className = "leyenda";
    series.forEach((s) => {
      const li = document.createElement("li");
      const i = document.createElement("i");
      i.style.background = s.c;
      if (s.tipo === "barra") i.className = "barra";
      if (s.dash) i.style.background = `repeating-linear-gradient(90deg, ${s.c} 0 4px, transparent 4px 7px)`;
      li.append(i, document.createTextNode(s.n));
      ul.appendChild(li);
    });
    cont.appendChild(ul);
    return ul.offsetHeight + 4;
  }

  function vacio(cont, txt) {
    cont.innerHTML = `<div class="sin-dato">${txt || "XM no ha publicado datos para este periodo."}</div>`;
  }

  /* Marco común: ejes, escalas y capa de interacción.
     o = { x: [etiquetas], series: [{n, v, c, tipo:'linea'|'barra', dash, eje:2}], dec, dec2, suf, suf2,
           apiladas, fechas: bool, cero: bool } */
  function dibujar(cont, o) {
    cont.innerHTML = "";
    const todas = o.series.flatMap((s) => s.v).filter((v) => v !== null && v !== undefined);
    if (!o.x || !o.x.length || !todas.length) return vacio(cont);
    const hLey = o.sinLeyenda ? 0 : leyenda(cont, o.series);
    const W = cont.clientWidth, H = cont.clientHeight - hLey;
    const s1 = o.series.filter((s) => s.eje !== 2), s2 = o.series.filter((s) => s.eje === 2);
    const n = o.x.length;

    const rango = (ss, apiladas) => {
      let vals = [];
      if (apiladas) {
        for (let i = 0; i < n; i++) {
          let pos = 0, neg = 0;
          ss.filter((s) => s.tipo === "barra").forEach((s) => { const v = s.v[i] || 0; v >= 0 ? (pos += v) : (neg += v); });
          vals.push(pos, neg);
        }
        ss.filter((s) => s.tipo !== "barra").forEach((s) => (vals = vals.concat(s.v)));
      } else ss.forEach((s) => (vals = vals.concat(s.v)));
      vals = vals.filter((v) => v !== null && v !== undefined);
      let mn = Math.min(...vals), mx = Math.max(...vals);
      if (o.cero !== false || ss.some((s) => s.tipo === "barra")) mn = Math.min(0, mn);
      if (ss.length && ss.every((s) => s.min !== undefined)) mn = Math.min(mn, ss[0].min);
      const pad = (mx - mn) * 0.04;
      return escala(mn === 0 ? 0 : mn - pad, mx + pad);
    };
    const e1 = rango(s1, o.apiladas), e2 = s2.length ? rango(s2, false) : null;

    const m = { t: 8, r: e2 ? 46 : 10, b: 26, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.titulo || "Gráfico" }, cont);
    svg.style.height = H + "px";
    const y = (v, e) => m.t + ih - ((v - e.min) / (e.max - e.min)) * ih;
    const hayBarras = o.series.some((s) => s.tipo === "barra");
    const banda = iw / n;
    const x = (i) => m.l + (hayBarras ? banda * (i + 0.5) : (n === 1 ? iw / 2 : (iw * i) / (n - 1)));

    const rej = el("g", { class: "rejilla-h" }, svg);
    const eje = el("g", { class: "eje" }, svg);
    e1.ticks.forEach((t) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(t, e1), y2: y(t, e1) }, rej);
      el("text", { x: m.l - 6, y: y(t, e1) + 4, "text-anchor": "end" }, eje).textContent = fmt(t, Math.abs(t) < 10 && t % 1 ? 1 : 0) + (o.sufEje1 || "");
    });
    if (e2) e2.ticks.forEach((t) => {
      el("text", { x: W - m.r + 6, y: y(t, e2) + 4 }, eje).textContent = fmt(t, 0) + (o.sufEje2 ?? o.suf2 ?? "");
    });
    // etiquetas del eje x: todas si caben; en series diarias, el primer día de cada mes
    let marcas = [];
    if (o.fechas) {
      o.x.forEach((f, i) => { if (f.endsWith("-01")) marcas.push(i); });
      const paso = Math.ceil(marcas.length / Math.max(1, Math.floor(iw / 70)));
      marcas = marcas.filter((_, k) => k % paso === 0);
    } else {
      const paso = Math.ceil(n / Math.max(1, Math.floor(iw / 52)));
      marcas = o.x.map((_, i) => i).filter((i) => i % paso === 0);
    }
    marcas.forEach((i) => {
      const t = o.fechas ? (() => { const [a, mm] = o.x[i].split("-"); return `${MESES[+mm - 1]}-${a.slice(2)}`; })() : o.x[i];
      el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, eje).textContent = t;
    });

    // barras
    const barras = o.series.filter((s) => s.tipo === "barra");
    if (barras.length) {
      const g = el("g", {}, svg);
      const ancho = banda * 0.72;
      for (let i = 0; i < n; i++) {
        let pos = 0, neg = 0;
        barras.forEach((s, k) => {
          const v = s.v[i];
          if (v === null || v === undefined) return;
          let x0, w, y0, y1;
          if (o.apiladas) {
            x0 = x(i) - ancho / 2; w = ancho;
            if (v >= 0) { y0 = pos; y1 = pos + v; pos = y1; } else { y0 = neg + v; y1 = neg; neg = y0; }
          } else {
            w = ancho / barras.length; x0 = x(i) - ancho / 2 + k * w; y0 = Math.min(0, v); y1 = Math.max(0, v);
          }
          const yy1 = y(y1, e1), yy0 = y(y0, e1);
          el("rect", { x: x0 + 0.5, y: yy1, width: Math.max(1, w - 1), height: Math.max(0.5, yy0 - yy1),
                       fill: typeof s.c === "function" ? s.c(v) : s.c }, g);
        });
      }
    }
    // áreas (detrás) y líneas
    o.series.filter((s) => s.tipo === "area").forEach((s) => {
      const e = s.eje === 2 ? e2 : e1, base = y(e.min, e);
      let tramo = [];
      const cerrar = () => {
        if (tramo.length > 1) {
          const d = `M${tramo[0][0]},${base}` + tramo.map(([a, b]) => `L${a},${b}`).join("") + `L${tramo[tramo.length - 1][0]},${base}Z`;
          el("path", { d, fill: s.relleno || s.c, "fill-opacity": s.opacidad ?? 0.35, stroke: "none" }, svg);
        }
        tramo = [];
      };
      s.v.forEach((v, i) => { if (v === null || v === undefined) cerrar(); else tramo.push([x(i).toFixed(1), y(v, e).toFixed(1)]); });
      cerrar();
    });
    o.series.filter((s) => s.tipo !== "barra").forEach((s) => {
      const e = s.eje === 2 ? e2 : e1;
      let d = "", abierto = false;
      s.v.forEach((v, i) => {
        if (v === null || v === undefined) { abierto = false; return; }
        d += `${abierto ? "L" : "M"}${x(i).toFixed(1)},${y(v, e).toFixed(1)}`;
        abierto = true;
      });
      el("path", { d, fill: "none", stroke: s.c, "stroke-width": s.grosor || 2, "stroke-dasharray": s.dash ? "5 4" : "none",
                   "stroke-linejoin": "round" }, svg);
    });

    // interacción: guía vertical y detalle del punto
    const guia = el("line", { class: "guia", y1: m.t, y2: m.t + ih, visibility: "hidden" }, svg);
    const capa = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" }, svg);
    const tip = tooltip();
    const mostrar = (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, hayBarras ? Math.floor((px - m.l) / banda) : Math.round(((px - m.l) / iw) * (n - 1))));
      guia.setAttribute("x1", x(i)); guia.setAttribute("x2", x(i)); guia.setAttribute("visibility", "visible");
      const etiqueta = o.fechas ? new Date(o.x[i] + "T12:00").toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" }) : o.x[i];
      tip.innerHTML = `<b>${etiqueta}</b><br>` + o.series.map((s) =>
        `${s.n}: ${fmt(s.v[i], s.eje === 2 ? (o.dec2 ?? 1) : (o.dec ?? 0), s.eje === 2 ? (o.suf2 || "") : (o.suf || ""))}`).join("<br>");
      tip.hidden = false;
      const tx = Math.min(ev.clientX + 14, window.innerWidth - tip.offsetWidth - 8);
      tip.style.left = tx + "px"; tip.style.top = (ev.clientY + 14) + "px";
    };
    capa.addEventListener("mousemove", mostrar);
    capa.addEventListener("mouseleave", () => { guia.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  function horizontal(cont, items, o = {}) {
    cont.innerHTML = "";
    if (!items || !items.length) return vacio(cont);
    const max = o.max || Math.max(...items.map((d) => d.valor || 0));
    items.forEach((d) => {
      const fila = document.createElement("div");
      fila.className = "fila";
      const pista = `<div class="pista"><div class="barra" style="width:${Math.max(0, (d.valor / max) * 100)}%${d.color ? `;background:${d.color}` : ""}"></div></div>`;
      fila.innerHTML = `<span class="nombre" title="${d.nombre}">${d.nombre}</span>${pista}<span class="valor">${d.texto || fmt(d.valor, o.dec ?? 0, o.suf || "")}</span>`;
      cont.appendChild(fila);
    });
  }

  window.G = { dibujar, horizontal, fmt, vacio };
})();
