/* Carga data/mem.json (generado cada día por GitHub Actions) y llena el portal. */
(function () {
  const C = { tinta: "#12232E", agua: "#1D6F8F", aguaClaro: "#9CCFE0", precio: "#D98E04", gris: "#8C979E", claro: "#CBD3D0",
              sube: "#B3412F", baja: "#2F7D4F", demanda: "#4F6D7A" };
  const FUENTE = { "Hidráulica": "#1D6F8F", "Carbón": "#3E3A36", "Gas": "#C98A4B", "Líquidos": "#9C8F80", "Biomasa": "#7A8F3C",
                   "Solar": "#E8B829", "Eólica": "#7FB8C8", "Cogeneración": "#A3ABB0" };
  const ESTADO = { verde: "#2F7D4F", ambar: "#9A6300", rojo: "#B3412F", gris: "#56656F" };
  const $ = (id) => document.getElementById(id);
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let D = null;

  function indicador(k) {
    const d = document.createElement("div");
    d.className = "ind";
    const estado = k.semaforo ? `<span class="ind__estado" data-estado="${k.semaforo}">${esc(k.nota)}</span>` : "";
    d.innerHTML = `<p class="ind__rotulo">${esc(k.rotulo)}</p>` +
      `<p class="ind__valor">${esc(k.valor)}<span class="ind__unidad">${esc(k.unidad)}</span></p>` +
      (k.variacion ? `<p class="ind__variacion">${esc(k.variacion)}</p>` : "") +
      (estado || (k.nota ? `<p class="ind__nota">${esc(k.nota)}</p>` : ""));
    return d;
  }

  const rank = (lista) => (lista || []).map((d) => ({ nombre: d.agente, valor: d.gwh, texto: `${G.fmt(d.gwh, 0)} (${G.fmt(d.part, 1)}%)` }));

  function textos() {
    const m = D.meta;
    $("titular-principal").textContent = D.titulares.tablero;
    $("contexto").textContent = `Mercado eléctrico de Colombia, ${m.mes_largo}. Series diarias hasta el ${m.corte_diario}; ` +
      `transacciones hasta el ${m.corte_tx}.`;
    document.querySelectorAll("[data-titular]").forEach((h) => (h.textContent = D.titulares[h.dataset.titular] || ""));
    $("pie-texto").textContent = `Fuente: XM, API Sinergox (servapibi.xm.com.co) y SIMEM (simem.co). Periodo analizado: ${m.periodo}. ` +
      `Actualizado automáticamente el ${m.generado}, hora de Colombia.`;
    $("cap-est-precio").textContent = `Precio por mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores ($/kWh)`;
    $("cap-est-embalse").textContent = `Embalse al cierre de cada mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores (%)`;
    const fw = D.contratos_mercado.forward;
    if (fw.publicacion) $("cap-forward").textContent = `Contratos con entrega futura, publicación de SIMEM del ${fw.publicacion} ($/kWh)`;

    const k = $("kpis"); k.innerHTML = ""; D.kpis.forEach((x) => k.appendChild(indicador(x)));
    $("kpis-precio").innerHTML = D.precio.kpis.map((x) =>
      `<div><dt>${esc(x.rotulo)}</dt><dd>${esc(x.valor)}<small>${esc(x.unidad)}</small></dd><p>${esc(x.variacion)}</p></div>`).join("");
    const em = D.embalses;
    if (em.condicion) {
      const e = $("estatuto");
      e.hidden = false;
      e.innerHTML = `Condición del sistema según el Estatuto de Riesgo de Desabastecimiento: <b style="background:${ESTADO[em.semaforo] || ESTADO.gris}">${esc(em.condicion)}</b>`;
    }
  }

  function graficos() {
    const L = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "linea" }, extra || {});
    const B = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "barra" }, extra || {});

    // portada: agua y precio en el mismo eje de tiempo
    const em = D.embalses, pd = D.precio.diario;
    const precioDia = Object.fromEntries(pd.x.map((f, i) => [f, pd.bolsa[i]]));
    G.dibujar($("g-agua-precio"), { x: em.x, fechas: true, sinLeyenda: true, dec: 1, suf: "%", sufEje1: "%", dec2: 0, suf2: " $/kWh", sufEje2: "",
      series: [
        Object.assign(L("Embalses", em.actual, C.agua, { tipo: "area", relleno: C.aguaClaro, opacidad: 0.55, grosor: 2 }), { min: 0 }),
        L("Precio de bolsa", em.x.map((f) => precioDia[f] ?? null), C.precio, { eje: 2, grosor: 2.2 })] });

    G.dibujar($("g-precio-diario"), { x: pd.x, fechas: true, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio de bolsa", pd.bolsa, C.precio, { grosor: 2 }), L("Máximo horario", pd.max_h, "#EBC67A", { grosor: 1 }),
      L("Precio de escasez", pd.escasez, C.sube, { dash: true, grosor: 1.5 })] });
    G.dibujar($("g-precio-mensual"), { x: D.precio.mensual.x, dec: 1, suf: " $/kWh", series: [
      B("Últimos 12 meses", D.precio.mensual.actual, C.precio), B("Año anterior", D.precio.mensual.anterior, C.claro)] });

    const e = D.estacionalidad;
    [["g-est-precio", e.precio, C.precio, " $/kWh"], ["g-est-embalse", e.embalse, C.agua, "%"]].forEach(([id, s, c, suf]) =>
      G.dibujar($(id), { x: s.x, cero: false, dec: 1, suf, series: [
        L(String(e.anio), s.actual, c, { grosor: 2.8 }), L("Promedio histórico", s.prom, C.tinta, { dash: true, grosor: 1.5 }),
        L("Mínimo", s.min, C.claro, { grosor: 1.2 }), L("Máximo", s.max, C.gris, { grosor: 1.2 })] }));

    const cm = D.contratos_mercado;
    G.dibujar($("g-contratos"), { x: cm.x, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Bolsa", cm.bolsa, C.precio, { grosor: 2.4 }), L("Contratos regulados", cm.regulado, C.agua), L("Contratos no regulados", cm.no_regulado, C.tinta)] });
    G.dibujar($("g-forward"), { x: cm.forward.x, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio ponderado", cm.forward.ppp, C.tinta, { grosor: 2.4 }), L("Percentil 5", cm.forward.p5, C.gris, { dash: true, grosor: 1.2 }),
      L("Percentil 95", cm.forward.p95, C.gris, { dash: true, grosor: 1.2 })] });

    G.dibujar($("g-embalse"), { x: em.x, fechas: true, dec: 1, suf: "%", series: [
      Object.assign(L("Volumen útil", em.actual, C.agua, { tipo: "area", relleno: C.aguaClaro, opacidad: 0.45 }), { min: 0 }),
      L("Un año antes", em.anterior, C.tinta, { dash: true, grosor: 1.3 })] });
    G.horizontal($("g-embalse-agentes"), em.agentes.map((a) => ({ nombre: a.agente, valor: a.pct, color: C.agua })), { max: 100, dec: 1, suf: "%" });
    const ap = D.aportes;
    G.dibujar($("g-aportes"), { x: ap.x, dec: 0, suf: " GWh", dec2: 0, suf2: "%", series: [
      B("Aportes", ap.aportes, C.agua), B("Media histórica", ap.media, C.claro), L("% de la media", ap.pct, C.tinta, { eje: 2 })] });

    const dm = D.demanda;
    G.dibujar($("g-demanda"), { x: dm.x, dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Últimos 12 meses", dm.actual, C.demanda), B("Año anterior", dm.anterior, C.claro), L("Variación anual", dm.var, C.precio, { eje: 2 })] });
    G.dibujar($("g-upme"), { x: dm.upme.x, cero: false, dec: 0, suf: " GWh", series: [
      L("Real", dm.upme.real, C.demanda, { grosor: 2.8 }), L("UPME bajo", dm.upme.bajo, C.gris, { dash: true, grosor: 1.2 }),
      L("UPME medio", dm.upme.medio, C.tinta, { dash: true, grosor: 1.5 }), L("UPME alto", dm.upme.alto, C.gris, { dash: true, grosor: 1.2 })] });

    const g = D.generacion;
    G.dibujar($("g-matriz"), { x: g.x, apiladas: true, dec: 0, suf: " GWh",
      series: Object.entries(g.fuentes).map(([f, v]) => B(f, v, FUENTE[f] || C.gris)) });
    G.horizontal($("g-participacion"), Object.entries(g.participacion).sort((a, b) => b[1] - a[1])
      .map(([f, v]) => ({ nombre: f, valor: v, color: FUENTE[f] })), { dec: 1, suf: "%", max: 100 });
    G.horizontal($("g-generadores"), rank(D.generadores.ranking));

    const b = D.bolsa;
    G.dibujar($("g-bolsa"), { x: b.x, dec: 0, suf: " GWh", dec2: 0, suf2: " mil millones", sufEje2: "", series: [
      B("Energía comprada (GWh)", b.gwh, C.baja), L("Valor (miles de millones de COP)", b.cop, C.tinta, { eje: 2 })] });
    G.horizontal($("g-compradores"), rank(b.compradores));
    G.horizontal($("g-vendedores"), rank(b.vendedores));
    const c = D.contratos;
    G.dibujar($("g-cobertura"), { x: c.x, dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Ventas en contratos", c.ventas, C.baja), B("Demanda comercial", c.demanda, C.claro),
      L("Demanda cubierta con contratos", c.cobertura, C.tinta, { eje: 2 })] });
    G.horizontal($("g-vend-contratos"), rank(c.vendedores));

    const r = D.restricciones;
    G.dibujar($("g-cargos"), { x: r.x, apiladas: true, dec: 1, series: [
      B("Restricciones", r.rest, C.sube), B("Desviaciones", r.desv, "#E3A08F"), B("AGC", r.agc, C.gris)] });
    G.dibujar($("g-unitario"), { x: r.x, dec: 2, suf: " $/kWh", series: [B("Costo por kWh", r.unitario, C.sube)] });
  }

  function navegacion() {
    const enlaces = [...document.querySelectorAll(".barra ul a")];
    const obs = new IntersectionObserver((entradas) => entradas.forEach((en) => {
      if (en.isIntersecting) enlaces.forEach((a) => a.setAttribute("aria-current", a.hash === "#" + en.target.id ? "true" : "false"));
    }), { rootMargin: "-35% 0px -60% 0px" });
    document.querySelectorAll("main .seccion").forEach((s) => obs.observe(s));
  }

  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => D && graficos(), 150); });

  fetch("data/mem.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { D = d; textos(); graficos(); navegacion(); })
    .catch(() => {
      $("titular-principal").textContent = "No se pudieron cargar los datos";
      $("contexto").textContent = "Vuelva a cargar la página en unos minutos. Si el problema sigue, revise la última ejecución de la tarea de actualización en GitHub (Actions).";
    });
})();
