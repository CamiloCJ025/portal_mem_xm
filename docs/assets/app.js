/* Carga data/mem.json (generado cada día por GitHub Actions) y llena el portal. */
(function () {
  const C = { navy: "#002F6D", azul: "#0050B6", celeste: "#91D9EA", verde: "#00A54E", gris: "#8A94A3", claro: "#C9D1DC", rojo: "#D64545", ambar: "#F2A900" };
  const FUENTE = { "Hidráulica": C.azul, "Carbón": C.navy, "Gas": "#6F93C8", "Líquidos": "#A9B8CC", "Biomasa": "#B08D57",
                   "Solar": C.verde, "Eólica": C.celeste, "Cogeneración": C.gris };
  const $ = (id) => document.getElementById(id);
  let D = null;

  function kpi(k, tono) {
    const div = document.createElement("div");
    div.className = "kpi";
    div.dataset.tono = k.seccion || tono;
    div.innerHTML =
      `<p class="kpi__rotulo">${k.rotulo}</p>` +
      (k.semaforo ? `<span class="kpi__semaforo" data-estado="${k.semaforo}" title="Condición del Estatuto de Riesgo"></span>` : "") +
      `<p class="kpi__valor">${k.valor}<span class="kpi__unidad">${k.unidad || ""}</span></p>` +
      (k.variacion ? `<p class="kpi__variacion">${k.variacion}</p>` : "") +
      (k.nota ? `<p class="kpi__nota">${k.nota}</p>` : "");
    return div;
  }

  const rank = (lista) => (lista || []).map((d) => ({ nombre: d.agente, valor: d.gwh, propio: d.propio,
    texto: `${G.fmt(d.gwh, 0)} (${G.fmt(d.part, 1)}%)` }));

  function textos() {
    const m = D.meta;
    $("corte").textContent = `Datos de XM hasta el ${m.corte_diario}; transacciones hasta el ${m.corte_tx}`;
    $("mes-largo").textContent = m.mes_largo;
    $("titular-principal").textContent = D.titulares.tablero;
    document.querySelectorAll("[data-titular]").forEach((h) => (h.textContent = D.titulares[h.dataset.titular] || ""));
    $("pie-texto").textContent = `Fuente: XM, API Sinergox (servapibi.xm.com.co) y SIMEM (simem.co). Periodo analizado: ${m.periodo}. ` +
      `Actualizado automáticamente el ${m.generado} (hora de Colombia).`;
    $("cap-est-precio").textContent = `Precio de bolsa por mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores ($/kWh)`;
    $("cap-est-embalse").textContent = `Embalse al cierre de cada mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores (%)`;
    if (D.contratos_mercado.forward.publicacion)
      $("cap-forward").textContent = `Contratos con entrega futura, publicación SIMEM del ${D.contratos_mercado.forward.publicacion} ($/kWh)`;

    const k = $("kpis"); k.innerHTML = ""; D.kpis.forEach((x) => k.appendChild(kpi(x)));
    const kp = $("kpis-precio"); kp.innerHTML = ""; D.precio.kpis.forEach((x) => kp.appendChild(kpi(x, "mercado")));
    const p = D.propio, kpp = $("kpis-propio"); kpp.innerHTML = "";
    [{ rotulo: "Generación en 12 meses", valor: G.fmt(p.generacion, 0), unidad: "GWh", variacion: `${G.fmt(p.participacion, 1)}% de la generación del SIN` },
     { rotulo: "Contratos frente a recursos propios", valor: G.fmt(p.balance, 0), unidad: "%", nota: "Ventas en contratos ÷ (generación ideal + compras en contratos)" }]
      .forEach((x) => kpp.appendChild(kpi(x, "propio")));
  }

  function graficos() {
    const L = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "linea" }, extra || {});
    const B = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "barra" }, extra || {});
    const p = D.precio;
    G.dibujar($("g-precio-diario"), { x: p.diario.x, fechas: true, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio de bolsa", p.diario.bolsa, C.azul), L("Máximo horario", p.diario.max_h, C.celeste, { grosor: 1.2 }),
      L("Precio de escasez", p.diario.escasez, C.rojo, { dash: true, grosor: 1.5 })] });
    G.dibujar($("g-precio-mensual"), { x: p.mensual.x, dec: 1, suf: " $/kWh", series: [
      B("Periodo", p.mensual.actual, C.azul), B("Año anterior", p.mensual.anterior, C.claro)] });

    const e = D.estacionalidad;
    [["g-est-precio", e.precio, 1, " $/kWh"], ["g-est-embalse", e.embalse, 1, "%"]].forEach(([id, s, d, suf]) =>
      G.dibujar($(id), { x: s.x, cero: false, dec: d, suf, series: [
        L(String(e.anio), s.actual, C.azul, { grosor: 2.6 }), L("Promedio histórico", s.prom, C.navy, { dash: true }),
        L("Mínimo", s.min, C.celeste, { grosor: 1.2 }), L("Máximo", s.max, C.gris, { grosor: 1.2 })] }));

    const cm = D.contratos_mercado;
    G.dibujar($("g-contratos"), { x: cm.x, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Bolsa", cm.bolsa, C.azul), L("Contratos regulado", cm.regulado, C.verde), L("Contratos no regulado", cm.no_regulado, C.navy)] });
    G.dibujar($("g-forward"), { x: cm.forward.x, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio ponderado", cm.forward.ppp, C.azul), L("Percentil 5", cm.forward.p5, C.celeste, { grosor: 1.2 }),
      L("Percentil 95", cm.forward.p95, C.navy, { grosor: 1.2 })] });

    const dm = D.demanda;
    G.dibujar($("g-demanda"), { x: dm.x, dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Periodo", dm.actual, C.azul), B("Año anterior", dm.anterior, C.claro), L("Variación anual", dm.var, C.verde, { eje: 2 })] });
    G.dibujar($("g-upme"), { x: dm.upme.x, cero: false, dec: 0, suf: " GWh", series: [
      L("Real", dm.upme.real, C.azul, { grosor: 2.6 }), L("UPME bajo", dm.upme.bajo, C.celeste, { dash: true }),
      L("UPME medio", dm.upme.medio, C.navy, { dash: true }), L("UPME alto", dm.upme.alto, C.gris, { dash: true })] });

    const r = D.restricciones;
    G.dibujar($("g-cargos"), { x: r.x, apiladas: true, dec: 1, series: [
      B("Restricciones", r.rest, C.azul), B("Desviaciones", r.desv, C.celeste), B("AGC", r.agc, C.verde)] });
    G.dibujar($("g-unitario"), { x: r.x, dec: 2, suf: " $/kWh", series: [B("Costo por kWh", r.unitario, C.navy)] });

    const em = D.embalses;
    G.dibujar($("g-embalse"), { x: em.x, fechas: true, cero: false, dec: 1, suf: "%", series: [
      L("Volumen útil", em.actual, C.azul, { grosor: 2.4 }), L("Un año antes", em.anterior, C.gris, { dash: true })] });
    G.horizontal($("g-embalse-agentes"), em.agentes.map((a) => ({ nombre: a.agente, valor: a.pct, propio: a.propio })), { max: 100, dec: 1, suf: "%" });

    const ap = D.aportes;
    G.dibujar($("g-aportes"), { x: ap.x, dec: 0, suf: " GWh", dec2: 0, suf2: "%", series: [
      B("Aportes", ap.aportes, C.azul), B("Media histórica", ap.media, C.claro), L("% de la media", ap.pct, C.verde, { eje: 2 })] });

    const g = D.generacion;
    G.dibujar($("g-matriz"), { x: g.x, apiladas: true, dec: 0, suf: " GWh",
      series: Object.entries(g.fuentes).map(([f, v]) => B(f, v, FUENTE[f] || C.gris)) });
    G.horizontal($("g-participacion"), Object.entries(g.participacion).sort((a, b) => b[1] - a[1])
      .map(([f, v]) => ({ nombre: f, valor: v, color: FUENTE[f] })), { dec: 1, suf: "%", max: 100 });
    G.horizontal($("g-generadores"), rank(D.generadores.ranking));

    const b = D.bolsa;
    G.dibujar($("g-bolsa"), { x: b.x, dec: 0, suf: " GWh", dec2: 0, suf2: "", series: [
      B("Energía comprada (GWh)", b.gwh, C.verde), L("Valor (miles de millones de COP)", b.cop, C.navy, { eje: 2 })] });
    G.horizontal($("g-compradores"), rank(b.compradores));
    G.horizontal($("g-vendedores"), rank(b.vendedores));

    const c = D.contratos;
    G.dibujar($("g-cobertura"), { x: c.x, dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Ventas en contratos", c.ventas, C.verde), B("Demanda comercial", c.demanda, C.claro),
      L("Demanda cubierta con contratos", c.cobertura, C.navy, { eje: 2 })] });
    G.horizontal($("g-vend-contratos"), rank(c.vendedores));

    const pr = D.propio;
    G.dibujar($("g-propio-gen"), { x: pr.x, apiladas: true, dec: 0, suf: " GWh",
      series: Object.entries(pr.fuentes).map(([f, v]) => B(f, v, FUENTE[f] || C.gris)) });
    G.dibujar($("g-propio-contratos"), { x: pr.x, dec: 0, suf: " GWh", series: [
      B("Ventas en contratos", pr.ventas_contratos, C.verde), B("Generación ideal", pr.gen_ideal, C.navy),
      B("Compras en contratos", pr.compras_contratos, C.celeste)] });
    G.dibujar($("g-propio-neto"), { x: pr.x, dec: 0, suf: " GWh", series: [
      B("Neto en bolsa", pr.neto_bolsa, (v) => (v >= 0 ? C.verde : C.rojo))] });
  }

  // sección visible en la navegación
  function navegacion() {
    const enlaces = [...document.querySelectorAll(".navegacion a")];
    const obs = new IntersectionObserver((entradas) => entradas.forEach((en) => {
      if (en.isIntersecting) enlaces.forEach((a) => a.setAttribute("aria-current", a.hash === "#" + en.target.id ? "true" : "false"));
    }), { rootMargin: "-40% 0px -55% 0px" });
    document.querySelectorAll("main .seccion").forEach((s) => obs.observe(s));
  }

  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => D && graficos(), 150); });

  fetch("data/mem.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { D = d; textos(); graficos(); navegacion(); })
    .catch(() => {
      $("titular-principal").textContent = "No se pudieron cargar los datos";
      $("corte").textContent = "Vuelva a cargar la página en unos minutos. Si el problema sigue, revise la última ejecución de la tarea de actualización en GitHub.";
    });
})();
