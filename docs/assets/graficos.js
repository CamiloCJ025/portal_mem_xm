/* Gráficos SVG sin dependencias: líneas, áreas, barras (agrupadas o apiladas, con línea en eje secundario) y barras
   horizontales en HTML. Leyenda interactiva (clic para mostrar u ocultar una serie) y exportación a CSV. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const nf = (d) => new Intl.NumberFormat("es-CO", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmt = (v, d = 0, suf = "") => (v === null || v === undefined || Number.isNaN(v) ? "sin dato" : nf(d).format(v) + suf);
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  const vacioTxt = "XM no ha publicado datos para esta selección.";

  function el(tag, attrs, padre) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (padre) padre.appendChild(n);
    return n;
  }

  function escala(min, max, n = 5) {
    if (!isFinite(min) || !isFinite(max)) { min = 0; max = 1; }
    if (min === max) max = min + 1;
    const paso0 = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(paso0)));
    const paso = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((p) => p >= paso0);
    const a = Math.floor(min / paso) * paso, b = Math.ceil(max / paso) * paso;
    const ticks = [];
    for (let v = a; v <= b + paso / 2; v += paso) ticks.push(+v.toFixed(10));
    return { min: a, max: b, ticks };
  }

  function vacio(cont, txt) {
    cont.innerHTML = `<div class="sin-dato">${txt || vacioTxt}</div>`;
  }

  function leyenda(cont, o) {
    const ul = document.createElement("ul");
    ul.className = "leyenda";
    o.series.forEach((s) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-pressed", cont._ocultas.has(s.n) ? "false" : "true");
      b.title = "Mostrar u ocultar";
      const i = document.createElement("i");
      const c = s.c;
      i.style.background = s.tipo === "area" ? (s.relleno || c) : c;
      if (s.tipo === "barra") i.className = "barra";
      if (s.tipo === "area") { i.className = "area"; i.style.borderTop = `2px solid ${c}`; }
      if (s.dash) i.style.background = `repeating-linear-gradient(90deg, ${c} 0 4px, transparent 4px 7px)`;
      b.append(i, document.createTextNode(s.n));
      b.addEventListener("click", () => {
        cont._ocultas.has(s.n) ? cont._ocultas.delete(s.n) : cont._ocultas.add(s.n);
        dibujar(cont, o);
      });
      li.appendChild(b);
      ul.appendChild(li);
    });
    cont.appendChild(ul);
    return ul.offsetHeight + 4;
  }

  /* o = { x, series: [{n, v, c, tipo:'linea'|'area'|'barra', dash, eje:2, grosor, relleno, opacidad, min}],
           dec, dec2, suf, suf2, sufEje1, sufEje2, apiladas, fechas, cero } */
  function dibujar(cont, o) {
    cont._o = o;
    cont._items = null; cont._tabla = null;
    cont._ocultas = cont._ocultas || new Set();
    cont.innerHTML = "";
    const todas = o.series.flatMap((s) => s.v).filter((v) => v !== null && v !== undefined);
    if (!o.x || !o.x.length || !todas.length) return vacio(cont);
    const hLey = leyenda(cont, o);
    const vis = o.series.filter((s) => !cont._ocultas.has(s.n));
    // en pantallas estrechas el área de dibujo no se encoge por la leyenda, que ocupa varias líneas
    const W = cont.clientWidth, angosto = W < 560;
    const H = angosto ? (cont.classList.contains("lienzo--alto") ? 260 : 220) : Math.max(140, cont.clientHeight - hLey);
    const s1 = vis.filter((s) => s.eje !== 2), s2 = vis.filter((s) => s.eje === 2);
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
      if (!vals.length) return escala(0, 1);
      let mn = Math.min(...vals), mx = Math.max(...vals);
      if (o.cero !== false || ss.some((s) => s.tipo === "barra")) mn = Math.min(0, mn);
      if (ss.some((s) => s.min !== undefined)) mn = Math.min(mn, ...ss.filter((s) => s.min !== undefined).map((s) => s.min));
      const pad = (mx - mn) * 0.04;
      return escala(mn === 0 ? 0 : mn - pad, mx + pad);
    };
    const e1 = rango(s1, o.apiladas), e2 = s2.length ? rango(s2, false) : null;

    const m = { t: 8, r: e2 ? (angosto ? 44 : 50) : 10, b: 26, l: angosto ? 42 : 50 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": cont.closest("figure")?.querySelector("figcaption")?.textContent || "Gráfico" }, cont);
    svg.style.height = H + "px";
    const y = (v, e) => m.t + ih - ((v - e.min) / (e.max - e.min)) * ih;
    const hayBarras = o.series.some((s) => s.tipo === "barra");
    const banda = iw / n;
    const x = (i) => m.l + (hayBarras ? banda * (i + 0.5) : (n === 1 ? iw / 2 : (iw * i) / (n - 1)));

    const rej = el("g", { class: "rejilla-h" }, svg);
    const eje = el("g", { class: "eje" }, svg);
    const decEje = (e) => (e.ticks.some((t) => t % 1) ? 1 : 0);
    e1.ticks.forEach((t) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(t, e1), y2: y(t, e1) }, rej);
      el("text", { x: m.l - 6, y: y(t, e1) + 4, "text-anchor": "end" }, eje).textContent = fmt(t, decEje(e1)) + (o.sufEje1 || "");
    });
    if (e2) e2.ticks.forEach((t) => {
      el("text", { x: W - m.r + 6, y: y(t, e2) + 4 }, eje).textContent = fmt(t, decEje(e2)) + (o.sufEje2 ?? (o.suf2 === "%" ? "%" : ""));
    });
    let marcas = [];
    if (o.fechas && n <= 62) {          // pocos días: marcas por día
      const paso = Math.ceil(n / Math.max(1, Math.floor(iw / 58)));
      for (let i = n - 1; i >= 0; i -= paso) marcas.unshift(i);
    } else if (o.fechas) {
      o.x.forEach((f, i) => { if (f.endsWith("-01")) marcas.push(i); });
      if (!marcas.length) marcas = [0];
      const paso = Math.ceil(marcas.length / Math.max(1, Math.floor(iw / 70)));
      marcas = marcas.filter((_, k) => k % paso === 0);
    } else if (o.marcasCada) {          // p. ej. una marca por día en series horarias
      marcas = o.x.map((_, i) => i).filter((i) => i % o.marcasCada === 0);
      const paso = Math.ceil(marcas.length / Math.max(1, Math.floor(iw / 70)));
      marcas = marcas.filter((_, k) => k % paso === 0);
    } else {
      const paso = Math.ceil(n / Math.max(1, Math.floor(iw / 52)));
      marcas = o.x.map((_, i) => i).filter((i) => i % paso === 0);
    }
    marcas.forEach((i) => {
      const t = o.fechas ? (() => { const [a, mm, dd] = o.x[i].split("-");
        return n <= 62 ? `${+dd} ${MESES[+mm - 1]}` : `${MESES[+mm - 1]}-${a.slice(2)}`; })() : (o.etiquetas ? o.etiquetas[i] : o.x[i]);
      el("text", { x: x(i), y: H - 8, "text-anchor": "middle" }, eje).textContent = t;
    });

    // barras
    const barras = vis.filter((s) => s.tipo === "barra");
    if (barras.length) {
      const g = el("g", {}, svg);
      const ancho = banda * 0.7;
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
          const eb = s.eje === 2 && e2 ? e2 : e1, yy1 = y(y1, eb), yy0 = y(y0, eb);
          el("rect", { x: x0 + 0.5, y: yy1, width: Math.max(1, w - 1), height: Math.max(0.5, yy0 - yy1),
                       fill: s.c }, g);
        });
      }
    }
    // áreas (detrás de las líneas)
    vis.filter((s) => s.tipo === "area").forEach((s) => {
      const e = s.eje === 2 ? e2 : e1, base = y(e.min, e);
      let tramo = [];
      const cerrar = () => {
        if (tramo.length > 1) {
          const d = `M${tramo[0][0]},${base}` + tramo.map(([a, b]) => `L${a},${b}`).join("") + `L${tramo[tramo.length - 1][0]},${base}Z`;
          el("path", { d, fill: s.relleno || s.c, "fill-opacity": s.opacidad ?? 0.9, stroke: "none" }, svg);
        }
        tramo = [];
      };
      s.v.forEach((v, i) => { if (v === null || v === undefined) cerrar(); else tramo.push([x(i).toFixed(1), y(v, e).toFixed(1)]); });
      cerrar();
    });
    vis.filter((s) => s.tipo !== "barra").forEach((s) => {
      const e = s.eje === 2 ? e2 : e1;
      let d = "", abierto = false;
      s.v.forEach((v, i) => {
        if (v === null || v === undefined) { abierto = false; return; }
        d += `${abierto ? "L" : "M"}${x(i).toFixed(1)},${y(v, e).toFixed(1)}`;
        abierto = true;
      });
      el("path", { d, fill: "none", stroke: s.c, "stroke-width": s.grosor || 2, "stroke-dasharray": typeof s.dash === "string" ? s.dash : s.dash ? "5 4" : "none",
                   "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    });

    // detalle al pasar el puntero (ratón, lápiz o toque)
    const guia = el("line", { class: "guia", y1: m.t, y2: m.t + ih, visibility: "hidden" }, svg);
    const capa = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" }, svg);
    const tip = document.getElementById("tooltip");
    const indice = (ev) => {
      const r = svg.getBoundingClientRect();
      const px = ((ev.clientX - r.left) / r.width) * W;
      return Math.max(0, Math.min(n - 1, hayBarras ? Math.floor((px - m.l) / banda) : Math.round(((px - m.l) / iw) * (n - 1))));
    };
    if (o.marca !== undefined && o.marca >= 0 && o.marca < n) {
      el("line", { class: "marca-dia", x1: x(o.marca), x2: x(o.marca), y1: m.t, y2: m.t + ih }, svg);
      svg.insertBefore(svg.lastChild, guia);
    }
    if (o.alElegir) {
      capa.style.cursor = "pointer";
      capa.addEventListener("click", (ev) => { tip.hidden = true; o.alElegir(indice(ev)); });
    }
    const mostrar = (ev) => {
      const i = indice(ev);
      guia.setAttribute("x1", x(i)); guia.setAttribute("x2", x(i)); guia.setAttribute("visibility", "visible");
      const etiqueta = o.fechas ? new Date(o.x[i] + "T12:00").toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" }) : o.x[i];
      const muestra = (s) => `<i class="${s.tipo === "barra" || s.tipo === "area" ? "cuadro" : s.dash ? "guiones" : ""}" style="--c:${s.c}"></i>`;
      tip.innerHTML = `<b>${etiqueta}</b>` + vis.map((s) =>
        `<span>${muestra(s)}${s.n}: ${fmt(s.v[i], s.eje === 2 ? (o.dec2 ?? 1) : (o.dec ?? 0), s.eje === 2 ? (o.suf2 || "") : (o.suf || ""))}</span>`).join("");
      tip.hidden = false;
      tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - tip.offsetWidth - 8) + "px";
      tip.style.top = Math.min(ev.clientY + 14, window.innerHeight - tip.offsetHeight - 8) + "px";
    };
    capa.addEventListener("pointermove", mostrar);
    capa.addEventListener("pointerdown", mostrar);          // toque en celular
    capa.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "touch") return; guia.setAttribute("visibility", "hidden"); tip.hidden = true; });
  }

  if (!window._ocultarTip) {
    window._ocultarTip = true;
    const ocultar = () => { const t = document.getElementById("tooltip"); if (t) t.hidden = true; };
    document.addEventListener("pointerdown", (ev) => { if (!ev.target.closest || !ev.target.closest(".lienzo svg")) ocultar(); });
    window.addEventListener("scroll", ocultar, { passive: true });
  }

  function horizontal(cont, items, o = {}) {
    cont._items = items; cont._csvValor = o.csvValor;
    cont._o = null; cont._tabla = null;
    cont.innerHTML = "";
    if (!items || !items.length) return vacio(cont, o.vacio);
    const max = o.max || Math.max(...items.map((d) => d.valor || 0)) || 1;
    items.forEach((d) => {
      const fila = document.createElement("div");
      fila.className = "fila";
      const ancho = Math.max(0, Math.min(100, ((d.valor || 0) / max) * 100));
      const nombre = document.createElement("span");
      nombre.className = "nombre"; nombre.title = d.nombre; nombre.textContent = d.nombre;
      if (d.detalle) { const sm = document.createElement("small"); sm.textContent = d.detalle; nombre.appendChild(sm); }
      const pista = document.createElement("div");
      pista.className = "pista";
      pista.innerHTML = `<div class="barra" style="width:${ancho}%${d.color ? `;background:${d.color}` : ""}"></div>`;
      const valor = document.createElement("span");
      valor.className = "valor"; valor.textContent = d.texto || fmt(d.valor, o.dec ?? 0, o.suf || "");
      fila.append(nombre, pista, valor);
      cont.appendChild(fila);
    });
  }

  /* Cascada horizontal: pasos = [{nombre, valor, total, color, texto}]. Un paso total va de 0 a su valor; los demás
     flotan desde el acumulado anterior. Mismo marcado que horizontal(), así comparte estilos y la descarga en CSV. */
  function cascada(cont, pasos, o = {}) {
    cont._items = pasos; cont._csvValor = o.csvValor;
    cont._o = null; cont._tabla = null;
    cont.innerHTML = "";
    if (!pasos || !pasos.length) return vacio(cont, o.vacio);
    let acum = 0;
    const tramos = pasos.map((d) => {
      const a = d.total ? 0 : acum, b = d.total ? d.valor : acum + d.valor;
      acum = b;
      return [Math.min(a, b), Math.max(a, b)];
    });
    const lo = Math.min(0, ...tramos.map((t) => t[0])), hi = Math.max(...tramos.map((t) => t[1])) || 1;
    const pct = (v) => ((v - lo) / (hi - lo)) * 100;
    pasos.forEach((d, i) => {
      const fila = document.createElement("div");
      fila.className = "fila" + (d.total ? " fila--total" : "");
      const nombre = document.createElement("span");
      nombre.className = "nombre"; nombre.title = d.nombre; nombre.textContent = d.nombre;
      const pista = document.createElement("div");
      pista.className = "pista";
      const [a, b] = tramos[i];
      pista.innerHTML = `<div class="barra" style="margin-left:${pct(a)}%;width:${Math.max(0.4, pct(b) - pct(a))}%;background:${d.color}"></div>`;
      const valor = document.createElement("span");
      valor.className = "valor"; valor.textContent = d.texto || fmt(d.valor, o.dec ?? 1, o.suf || "");
      fila.append(nombre, pista, valor);
      cont.appendChild(fila);
    });
  }

  /* Tabla ordenable: cols = [{k, t, dec, num, decFila}], filas = [{...}]. Clic en el encabezado para ordenar;
     o.alElegir(fila) se llama al hacer clic en una fila. */
  function tabla(cont, cols, filas, o = {}) {
    cont._tabla = { cols, filas };
    cont._o = null; cont._items = null;
    cont._orden = cont._orden || o.orden || { k: cols.find((c) => c.num)?.k, desc: true };
    const pinta = () => {
      const { k, desc } = cont._orden;
      const orden = [...filas].sort((a, b) => {
        const x = a[k], y = b[k];
        if (x === y) return 0;
        if (x === null || x === undefined) return 1;
        if (y === null || y === undefined) return -1;
        return (typeof x === "number" ? x - y : String(x).localeCompare(String(y), "es")) * (desc ? -1 : 1);
      });
      cont.innerHTML = "";
      if (!orden.length) return vacio(cont, o.vacio);
      const t = document.createElement("table");
      const cab = cols.map((c) => {
        const s = c.k === k ? (desc ? "descending" : "ascending") : "none";
        return `<th scope="col" aria-sort="${s}" class="${c.num ? "num" : ""}"><button type="button" data-k="${c.k}">${c.t}${c.k === k ? (desc ? " ↓" : " ↑") : ""}</button></th>`;
      }).join("");
      t.innerHTML = `<thead><tr>${cab}</tr></thead>`;
      const tb = document.createElement("tbody");
      orden.slice(0, 500).forEach((f) => {
        const tr = document.createElement("tr");
        if (o.alElegir) { tr.tabIndex = 0; tr.className = "elegible"; if (o.elegida && o.elegida === f.c) tr.setAttribute("aria-current", "true"); }
        cols.forEach((c) => {
          const td = document.createElement("td");
          if (c.num) td.className = "num";
          const dec = c.decFila && f.dec !== undefined ? f.dec : (c.dec ?? 0);
          td.textContent = c.num ? (f[c.k] === null || f[c.k] === undefined ? "–" : fmt(f[c.k], dec)) : (f[c.k] ?? "");
          tr.appendChild(td);
        });
        if (o.alElegir) {
          tr.addEventListener("click", () => o.alElegir(f));
          tr.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); o.alElegir(f); } });
        }
        tb.appendChild(tr);
      });
      t.appendChild(tb);
      cont.appendChild(t);
      t.querySelectorAll("th button").forEach((b) => b.addEventListener("click", () => {
        const kk = b.dataset.k;
        cont._orden = { k: kk, desc: cont._orden.k === kk ? !cont._orden.desc : !!cols.find((c) => c.k === kk).num };
        pinta();
      }));
    };
    pinta();
  }

  /* CSV de lo que se ve (series visibles y periodo elegido); separador ';' y coma decimal para Excel en español */
  function csv(cont, nombre) {
    const q = (t) => `"${String(t ?? "").replace(/"/g, '""')}"`;
    const num = (v) => (v === null || v === undefined ? "" : String(v).replace(".", ","));
    const filas = [];
    if (cont._o) {
      const o = cont._o, vis = o.series.filter((s) => !cont._ocultas.has(s.n));
      filas.push([q(o.rotuloX || (o.fechas ? "Fecha" : "Mes")), ...vis.map((s) => q(s.n))].join(";"));
      o.x.forEach((xx, i) => filas.push([q(xx), ...vis.map((s) => num(s.v[i]))].join(";")));
    } else if (cont._tabla) {
      const { cols, filas: fs } = cont._tabla;
      filas.push(cols.map((c) => q(c.t)).join(";"));
      fs.forEach((f) => filas.push(cols.map((c) => (c.num ? num(f[c.k]) : q(f[c.k]))).join(";")));
    } else if (cont._items) {
      filas.push([q("Nombre"), q(cont._csvValor || "Valor")].join(";"));
      cont._items.forEach((d) => filas.push([q(d.nombre), num(d.csv ?? d.valor)].join(";")));
    } else return;
    const blob = new Blob(["﻿" + filas.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${nombre}.csv`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  window.G = { dibujar, horizontal, cascada, tabla, csv, fmt, vacio };
})();
