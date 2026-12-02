/* Portal del MEM: carga data/mem.json (generado cada día por GitHub Actions), aplica los filtros y dibuja. */
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento: solo esta visita */ } };
  const leer = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const ESTADO = { verde: "--verde", ambar: "--ambar", rojo: "--rojo", gris: "--gris-suave" };
  const VARIABLE = { gen: "generación real", cb: "compras en bolsa", vb: "ventas en bolsa", vc: "ventas en contratos" };

  let D = null;
  const S = { periodo: +(leer("mem-periodo") || 12), unidad: "gwh" };

  // colores del tema activo (los gráficos se vuelven a dibujar al cambiar de tema)
  function paleta() {
    const v = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const C = { navy: v("--navy"), azul: v("--azul"), celeste: v("--celeste"), area: v("--celeste-area"), medio: v("--azul-medio"),
                claro: v("--claro"), gris: v("--gris-suave"), tinta: v("--tinta"), verde: v("--verde"), rojo: v("--rojo"), ambar: v("--ambar") };
    C.fuente = { "Hidráulica": C.azul, "Carbón": v("--carbon"), "Gas": C.medio, "Líquidos": C.claro, "Biomasa": "#B08D57",
                 "Solar": C.verde, "Eólica": C.celeste, "Cogeneración": C.gris };
    return C;
  }

  // ---------------- filtros de periodo
  const ultimos = (arr) => (arr || []).slice(-S.periodo);
  function desdeDiario(fechas) {
    if (!fechas || !fechas.length) return 0;
    const u = new Date(fechas[fechas.length - 1] + "T12:00");
    const ini = new Date(u.getFullYear(), u.getMonth() - (S.periodo - 1), 1);
    const iso = `${ini.getFullYear()}-${String(ini.getMonth() + 1).padStart(2, "0")}-01`;
    const i = fechas.findIndex((f) => f >= iso);
    return i < 0 ? 0 : i;
  }
  const corteDiario = (o, claves) => {
    const i = desdeDiario(o.x), r = { x: o.x.slice(i) };
    claves.forEach((k) => (r[k] = (o[k] || []).slice(i)));
    return r;
  };

  // ---------------- textos fijos
  function indicador(k) {
    const d = document.createElement("div");
    d.className = "ind";
    d.innerHTML = `<p class="ind__rotulo">${esc(k.rotulo)}</p>` +
      `<p class="ind__valor">${esc(k.valor)}<span class="ind__unidad">${esc(k.unidad)}</span></p>` +
      (k.variacion ? `<p class="ind__variacion">${esc(k.variacion)}</p>` : "") +
      (k.semaforo ? `<span class="ind__estado" data-estado="${esc(k.semaforo)}">${esc(k.nota)}</span>`
                  : (k.nota ? `<p class="ind__nota">${esc(k.nota)}</p>` : ""));
    return d;
  }

  function textos() {
    const m = D.meta;
    $("titular-principal").textContent = D.titulares.tablero;
    $("contexto").textContent = `Mercado de Energía Mayorista de Colombia, ${m.mes_largo}. Series diarias hasta el ${m.corte_diario}; ` +
      `transacciones hasta el ${m.corte_tx}.`;
    document.querySelectorAll("[data-titular]").forEach((h) => { if (h.id !== "hallazgo-agentes") h.textContent = D.titulares[h.dataset.titular] || ""; });
    $("pie-texto").textContent = `Fuente: XM, API Sinergox (servapibi.xm.com.co) y SIMEM (simem.co). Periodo disponible: ${m.periodo}. ` +
      `Actualizado automáticamente el ${m.generado}, hora de Colombia.`;
    $("cap-est-precio").textContent = `Precio de bolsa por mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores ($/kWh)`;
    $("cap-est-embalse").textContent = `Volumen útil al cierre de cada mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores (%)`;
    const fw = D.contratos_mercado.forward;
    if (fw.publicacion) $("cap-forward").textContent = `Contratos con entrega futura, publicación de SIMEM del ${fw.publicacion} ($/kWh)`;
    const k = $("kpis"); k.innerHTML = ""; D.kpis.forEach((x) => k.appendChild(indicador(x)));
    $("kpis-precio").innerHTML = D.precio.kpis.map((x) =>
      `<div><dt>${esc(x.rotulo)}</dt><dd>${esc(x.valor)}<small>${esc(x.unidad)}</small></dd><p>${esc(x.variacion)}</p></div>`).join("");
  }

  function estatuto() {
    const em = D.embalses, e = $("estatuto");
    if (!em.condicion) return;
    e.hidden = false;
    e.innerHTML = `<i style="background:var(${ESTADO[em.semaforo] || "--gris-suave"})"></i>` +
      `Condición del sistema según el Estatuto de Riesgo de Desabastecimiento (SIMEM): <b>${esc(em.condicion)}</b>`;
  }

  // ---------------- explorador de agentes
  function agentes(C) {
    const met = $("f-metrica").value, act = $("f-actividad").value, nivel = $("f-nivel").value;
    const top = +$("f-top").value, q = $("f-buscar").value.trim().toLowerCase();
    const suma = (v) => ultimos(v).reduce((a, b) => a + (b || 0), 0);
    let filas = (D.agentes || []).filter((a) => a[met] && (!act || a.a === act)).map((a) => ({ ...a, total: suma(a[met]) }));
    if (nivel === "g") {
      const g = {};
      filas.forEach((a) => { (g[a.g] ||= { n: a.g, c: a.c.slice(0, 3), total: 0, k: 0 }); g[a.g].total += a.total; g[a.g].k++; });
      filas = Object.values(g);
    }
    filas = filas.filter((a) => a.total > 0).sort((a, b) => b.total - a.total);
    const total = filas.reduce((a, b) => a + b.total, 0);
    filas.forEach((a, i) => { a.part = total ? (a.total / total) * 100 : 0; a.puesto = i + 1; });

    // concentración por grupo empresarial sobre el universo filtrado (antes de la búsqueda y del límite)
    const grupos = {};
    filas.forEach((a) => { const k = nivel === "g" ? a.n : a.g; grupos[k] = (grupos[k] || 0) + a.part; });
    const cuotas = Object.values(grupos).sort((a, b) => b - a);
    const hhi = cuotas.reduce((s, p) => s + p * p, 0), cr3 = cuotas.slice(0, 3).reduce((s, p) => s + p, 0);

    const vista = (q ? filas.filter((a) => a.n.toLowerCase().includes(q) || a.c.toLowerCase().includes(q)) : filas).slice(0, top);
    G.horizontal($("g-agentes"), vista.map((a) => ({
      nombre: `${a.puesto}. ${a.n}`, detalle: nivel === "c" ? a.c : `${a.k} códigos`, valor: a.total, color: C.azul,
      texto: `${G.fmt(a.total, 0)} GWh (${G.fmt(a.part, 1)}%)` })), { vacio: "Ningún agente coincide con los filtros." });
    $("cap-agentes").textContent = `${nivel === "g" ? "Grupos empresariales" : "Agentes"} por ${VARIABLE[met]} en los últimos ${S.periodo} meses (GWh y participación)`;
    $("concentracion").innerHTML = [
      ["Total del periodo", G.fmt(total, 0), "GWh", act ? `Solo actividad de ${act.toLowerCase()}` : "Todas las actividades"],
      ["Índice HHI por grupo empresarial", G.fmt(hhi, 0), "", hhi > 2500 ? "Mercado muy concentrado (más de 2.500)" : hhi > 1500 ? "Concentración moderada (1.500 a 2.500)" : "Concentración baja (menos de 1.500)"],
      ["Participación de los 3 mayores grupos", G.fmt(cr3, 1), "%", `${filas.length} ${nivel === "g" ? "grupos" : "agentes"} con ${VARIABLE[met]} en el periodo`],
    ].map(([t, v, u, p]) => `<div><dt>${t}</dt><dd>${v}<small>${u}</small></dd><p>${p}</p></div>`).join("");
    const lider = filas[0];
    $("hallazgo-agentes").textContent = lider
      ? `En los últimos ${S.periodo} meses, los 3 mayores grupos empresariales concentran ${G.fmt(cr3, 0)}% de las ${VARIABLE[met]}` +
        ` (HHI ${G.fmt(hhi, 0)}); ${lider.n} lidera con ${G.fmt(lider.part, 1)}%.`
      : "No hay datos para la selección.";
  }

  // ---------------- gráficos
  function graficos() {
    const C = paleta();
    const L = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "linea" }, extra || {});
    const B = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "barra" }, extra || {});
    const A = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "area", relleno: C.area, opacidad: 0.9, min: 0 }, extra || {});
    const M = (o) => ultimos(o);

    // portada: embalses y precio de bolsa en el mismo eje de tiempo
    const em = corteDiario(D.embalses, ["actual", "anterior"]);
    const pd = corteDiario(D.precio.diario, ["bolsa", "max_h", "escasez"]);
    const pDia = Object.fromEntries(D.precio.diario.x.map((f, i) => [f, D.precio.diario.bolsa[i]]));
    G.dibujar($("g-hidro-precio"), { x: em.x, fechas: true, dec: 1, suf: "%", sufEje1: "%", dec2: 0, suf2: " $/kWh", sufEje2: "", series: [
      A("Volumen útil de los embalses (%)", em.actual, C.celeste, { grosor: 2 }),
      L("Precio de bolsa ($/kWh, eje derecho)", em.x.map((f) => pDia[f] ?? null), C.navy, { eje: 2, grosor: 2 })] });

    G.dibujar($("g-precio-diario"), { x: pd.x, fechas: true, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio de bolsa", pd.bolsa, C.azul, { grosor: 2 }), L("Máximo horario", pd.max_h, C.claro, { grosor: 1 }),
      L("Precio de escasez", pd.escasez, C.rojo, { dash: true, grosor: 1.3 })] });
    const pm = D.precio.mensual;
    G.dibujar($("g-precio-mensual"), { x: M(pm.x), dec: 1, suf: " $/kWh", series: [
      B("Este periodo", M(pm.actual), C.azul), B("Año anterior", M(pm.anterior), C.claro)] });
    const e = D.estacionalidad;
    [["g-est-precio", e.precio, " $/kWh"], ["g-est-embalse", e.embalse, "%"]].forEach(([id, s, suf]) =>
      G.dibujar($(id), { x: s.x, cero: false, dec: 1, suf, series: [
        L(String(e.anio), s.actual, C.azul, { grosor: 2.6 }), L("Promedio histórico", s.prom, C.navy, { dash: true, grosor: 1.5 }),
        L("Mínimo", s.min, C.celeste, { grosor: 1.2 }), L("Máximo", s.max, C.gris, { grosor: 1.2 })] }));

    const cm = D.contratos_mercado;
    G.dibujar($("g-contratos"), { x: M(cm.x), cero: false, dec: 1, suf: " $/kWh", series: [
      L("Bolsa", M(cm.bolsa), C.azul, { grosor: 2.4 }), L("Contratos regulados", M(cm.regulado), C.navy), L("Contratos no regulados", M(cm.no_regulado), C.celeste)] });
    G.dibujar($("g-forward"), { x: cm.forward.x, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio promedio ponderado", cm.forward.ppp, C.azul, { grosor: 2.4 }), L("Percentil 5", cm.forward.p5, C.gris, { dash: true, grosor: 1.2 }),
      L("Percentil 95", cm.forward.p95, C.gris, { dash: true, grosor: 1.2 })] });

    G.dibujar($("g-embalse"), { x: em.x, fechas: true, dec: 1, suf: "%", series: [
      A("Volumen útil", em.actual, C.azul, { grosor: 2 }), L("Un año antes", em.anterior, C.navy, { dash: true, grosor: 1.3 })] });
    G.horizontal($("g-embalse-agentes"), D.embalses.agentes.map((a) => ({ nombre: a.agente, valor: a.pct, color: C.celeste })), { max: 100, dec: 1, suf: "%" });
    const ap = D.aportes;
    G.dibujar($("g-aportes"), { x: M(ap.x), dec: 0, suf: " GWh", dec2: 0, suf2: "%", series: [
      B("Aportes", M(ap.aportes), C.azul), B("Media histórica", M(ap.media), C.claro), L("% de la media", M(ap.pct), C.navy, { eje: 2 })] });

    const dm = D.demanda;
    G.dibujar($("g-demanda"), { x: M(dm.x), dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Este periodo", M(dm.actual), C.azul), B("Año anterior", M(dm.anterior), C.claro), L("Variación anual", M(dm.var), C.navy, { eje: 2 })] });
    const u = dm.upme, iu = Math.max(0, u.x.indexOf(M(dm.x)[0]));
    G.dibujar($("g-upme"), { x: u.x.slice(iu), cero: false, dec: 0, suf: " GWh", series: [
      L("Real", u.real.slice(iu), C.azul, { grosor: 2.8 }), L("UPME escenario bajo", u.bajo.slice(iu), C.gris, { dash: true, grosor: 1.2 }),
      L("UPME escenario medio", u.medio.slice(iu), C.navy, { dash: true, grosor: 1.5 }), L("UPME escenario alto", u.alto.slice(iu), C.celeste, { dash: true, grosor: 1.2 })] });

    // generación por fuente, en GWh o en % del mes
    const g = D.generacion, fuentes = Object.keys(g.fuentes), xg = M(g.x);
    const totMes = xg.map((_, i) => fuentes.reduce((s, f) => s + (M(g.fuentes[f])[i] || 0), 0));
    const pct = S.unidad === "pct";
    G.dibujar($("g-matriz"), { x: xg, apiladas: true, dec: pct ? 1 : 0, suf: pct ? "%" : " GWh", sufEje1: pct ? "%" : "",
      series: fuentes.map((f) => B(f, M(g.fuentes[f]).map((v, i) => (pct ? (totMes[i] ? ((v || 0) / totMes[i]) * 100 : null) : v)), C.fuente[f] || C.gris)) });
    const totF = Object.fromEntries(fuentes.map((f) => [f, M(g.fuentes[f]).reduce((s, v) => s + (v || 0), 0)]));
    const tot = Object.values(totF).reduce((a, b) => a + b, 0);
    G.horizontal($("g-participacion"), fuentes.map((f) => ({ nombre: f, valor: tot ? (totF[f] / tot) * 100 : 0, color: C.fuente[f] }))
      .sort((a, b) => b.valor - a.valor), { dec: 1, suf: "%", max: 100 });

    agentes(C);

    const b = D.bolsa;
    G.dibujar($("g-bolsa"), { x: M(b.x), dec: 0, suf: " GWh", dec2: 0, suf2: " mil millones COP", sufEje2: "", series: [
      B("Energía comprada en bolsa (GWh)", M(b.gwh), C.azul), L("Valor (miles de millones de COP, eje derecho)", M(b.cop), C.navy, { eje: 2 })] });
    const c = D.contratos;
    G.dibujar($("g-cobertura"), { x: M(c.x), dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Ventas en contratos", M(c.ventas), C.azul), B("Demanda comercial", M(c.demanda), C.claro),
      L("Demanda cubierta con contratos (%, eje derecho)", M(c.cobertura), C.navy, { eje: 2 })] });

    const r = D.restricciones;
    G.dibujar($("g-cargos"), { x: M(r.x), apiladas: true, dec: 1, suf: " mil millones COP", series: [
      B("Restricciones aliviadas", M(r.rest), C.azul), B("Desviaciones", M(r.desv), C.celeste), B("AGC", M(r.agc), C.navy)] });
    G.dibujar($("g-unitario"), { x: M(r.x), dec: 2, suf: " $/kWh", series: [B("Costo de restricciones por kWh", M(r.unitario), C.azul)] });
  }

  // ---------------- controles
  function marcarPeriodo() {
    document.querySelectorAll("[data-periodo]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.periodo === S.periodo)));
    document.querySelectorAll("[data-unidad]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.unidad === S.unidad)));
  }
  function marcarTema() {
    const oscuro = document.documentElement.dataset.tema === "oscuro";
    const b = $("tema");
    b.setAttribute("aria-pressed", String(oscuro));
    b.textContent = oscuro ? "Modo claro" : "Modo oscuro";
  }
  function controles() {
    document.querySelectorAll("[data-periodo]").forEach((b) => b.addEventListener("click", () => {
      S.periodo = +b.dataset.periodo; guardar("mem-periodo", S.periodo); marcarPeriodo(); graficos();
    }));
    document.querySelectorAll("[data-unidad]").forEach((b) => b.addEventListener("click", () => {
      S.unidad = b.dataset.unidad; marcarPeriodo(); graficos();
    }));
    $("tema").addEventListener("click", () => {
      const t = document.documentElement.dataset.tema === "oscuro" ? "claro" : "oscuro";
      document.documentElement.dataset.tema = t; guardar("mem-tema", t); marcarTema(); if (D) graficos();
    });
    ["f-metrica", "f-actividad", "f-nivel", "f-top"].forEach((id) => $(id).addEventListener("change", () => agentes(paleta())));
    $("f-buscar").addEventListener("input", () => agentes(paleta()));
    document.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-csv]");
      if (b) G.csv($(b.dataset.csv), `${b.dataset.csv.replace(/^g-/, "mem-")}-${S.periodo}m`);
    });
    const enlaces = [...document.querySelectorAll(".navegacion a")];
    const obs = new IntersectionObserver((entradas) => entradas.forEach((en) => {
      if (en.isIntersecting) enlaces.forEach((a) => a.setAttribute("aria-current", a.hash === "#" + en.target.id ? "true" : "false"));
    }), { rootMargin: "-35% 0px -60% 0px" });
    document.querySelectorAll("main .seccion[id]").forEach((s) => obs.observe(s));
    let t;
    window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => D && graficos(), 150); });
  }

  if (![3, 6, 12].includes(S.periodo)) S.periodo = 12;
  marcarPeriodo(); marcarTema(); controles();
  fetch("data/mem.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { D = d; textos(); estatuto(); graficos(); })
    .catch(() => {
      $("titular-principal").textContent = "No se pudieron cargar los datos";
      $("contexto").textContent = "Vuelva a cargar la página en unos minutos. Si el problema sigue, revise la última ejecución de la tarea de actualización en GitHub (Actions).";
    });
})();
