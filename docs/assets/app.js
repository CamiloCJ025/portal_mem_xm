/* Portal del MEM: carga data/mem.json (generado cada día por GitHub Actions), aplica los filtros y dibuja. */
(function () {
  const $ = (id) => document.getElementById(id);
  const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento: solo esta visita */ } };
  const leer = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const VARIABLE = { gen: "generación real", cb: "compras en bolsa", vb: "ventas en bolsa", vc: "ventas en contratos" };
  const VARIABLE_ART = { gen: "la generación real", cb: "las compras en bolsa", vb: "las ventas en bolsa", vc: "las ventas en contratos" };

  let D = null;
  const S = { comparar: leer("mem-comparar") === "semana" ? "semana" : "fecha", periodo: +(leer("mem-periodo") || 12), unidad: "gwh", agrupa: "tec", vistadem: "mensual", planta: null,
              ventana: +(leer("mem-ventana") || 45), plantaR: null, dia: null,
              hsicep: +(leer("mem-hsicep") || 24) };
  const ESC_DASH = { PrecEscaAct: "10 5", PrecEscaPon: "6 3 2 3" };
  const ESC_COLOR = { PrecEscaAct: "--rojo", PrecEscaPon: "--ambar" };
  const TEC_COLOR = { "Hidráulica": "--azul", "Térmica": "--navy", "Solar": "--verde", "Eólica": "--celeste", "Cogeneración": "--gris-suave" };
  const suma = (v) => ultimos(v).reduce((a, b) => a + (b || 0), 0);
  const prom = (v) => { const x = ultimos(v).filter((y) => y !== null && y !== undefined); return x.length ? x.reduce((a, b) => a + b, 0) / x.length : null; };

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
    // mismo primer mes que las series mensuales; los días posteriores al último mes cerrado se muestran como extensión
    const MES_N = { ene: 1, feb: 2, mar: 3, abr: 4, may: 5, jun: 6, jul: 7, ago: 8, sep: 9, oct: 10, nov: 11, dic: 12 };
    const [mm, aa] = ultimos(D.precio.mensual.x)[0].split("-");
    const iso = `20${aa}-${String(MES_N[mm]).padStart(2, "0")}-01`;
    const i = fechas.findIndex((f) => f >= iso);
    return i < 0 ? 0 : i;
  }
  // hasta = "AAAA-MM-DD": en la banda del mes cerrado los diarios terminan el último día del mes del informe
  const corteDiario = (o, claves, hasta) => {
    const i = desdeDiario(o.x);
    let j = o.x.length;
    if (hasta) { j = o.x.findIndex((f) => f > hasta); if (j < 0) j = o.x.length; }
    const r = { x: o.x.slice(i, j) };
    claves.forEach((k) => (r[k] = (o[k] || []).slice(i, j)));
    return r;
  };
  const finMes = () => (D && D.meta.corte_tx_iso) || undefined;
  // diarios de la banda del mes cerrado: llegan hasta el último día publicado y la línea vertical marca el cierre del mes
  const conCierre = (o, claves) => {
    const r = corteDiario(o, claves);
    let i = -1; r.x.forEach((f, k) => { if (f <= finMes()) i = k; });
    r.marca = i >= 0 && i < r.x.length - 1 ? i : undefined;
    return r;
  };

  // ---------------- textos fijos
  function indicador(k) {
    const d = document.createElement("div");
    d.className = "ind";
    d.innerHTML = `<p class="ind__rotulo">${esc(k.rotulo)}</p>` +
      `<p class="ind__valor">${esc(k.valor)}<span class="ind__unidad">${esc(k.unidad)}</span></p>` +
      (k.variacion ? `<p class="ind__variacion">${esc(k.variacion)}</p>` : "") +
      (k.nota ? `<p class="ind__nota">${esc(k.nota)}</p>` : "");
    return d;
  }

  const MESES_L = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const mesLargo = (iso) => { if (!iso) return ""; const [a, mm] = iso.split("-"); const t = `${MESES_L[+mm - 1]} de ${a}`; return t[0].toUpperCase() + t.slice(1); };
  const MES_C = { ene: 0, feb: 1, mar: 2, abr: 3, may: 4, jun: 5, jul: 6, ago: 7, sep: 8, oct: 9, nov: 10, dic: 11 };
  const mesCortoLargo = (c) => { const [mm, aa] = (c || "").split("-"); return mm in MES_C ? `${MESES_L[MES_C[mm]]} de 20${aa}` : c; };
  const diaLargo = (iso) => new Date(iso + "T12:00").toLocaleDateString("es-CO", { day: "numeric", month: "long", year: "numeric" });

  // cabeceras de banda y regla de tiempo del encabezado: la fecha de corte y el alcance del control de cada banda
  function bandas() {
    const m = D.meta, R = D.reciente, xm = ultimos(D.precio.mensual.x);
    const xd = R && R.x ? R.x.slice(-S.ventana) : [];
    $("fecha-diario").textContent = `Hasta el ${m.corte_diario}`;
    $("alcance-diario").textContent = xd.length ? `Últimos ${S.ventana} días, del ${diaLargo(xd[0])} al ${diaLargo(xd[xd.length - 1])}. ` +
      "Cada gráfico muestra el último día que XM ha publicado para esa variable." : "";
    $("fecha-mes").textContent = mesLargo(m.corte_tx_iso);
    $("alcance-mes").textContent = `Últimos ${S.periodo} meses, de ${mesCortoLargo(xm[0])} a ${mesCortoLargo(xm[xm.length - 1])}, ` +
      `frente a los mismos meses del año anterior. Los gráficos diarios de esta banda siguen hasta el último día publicado; ` +
      `la línea vertical marca el cierre del ${m.corte_tx}.`;
    const f = m.futuro || (D.sicep && D.sicep.x ? { desde: D.sicep.x[0], publicacion: D.sicep.publicacion } : {});
    $("fecha-futuro").textContent = f.desde ? `Desde ${mesCortoLargo(f.desde)}` : "Sin publicación de SIMEM";
    $("alcance-futuro").textContent = f.publicacion ? `Publicación de SIMEM del ${f.publicacion}; horizonte de ${S.hsicep} meses de entrega.` : "";
    const [, mmD, ddD] = (m.corte_diario_iso || "--").split("-");
    $("regla-diario").textContent = mmD ? `al ${+ddD} ${Object.keys(MES_C)[+mmD - 1]}` : "";
    $("regla-mes").textContent = m.mes;
    $("regla-futuro").textContent = f.desde ? `desde ${f.desde}` : "";
  }

  // portada: hasta qué día llega cada tipo de dato de la operación diaria
  function fechasDiarias() {
    const ult = (arr) => (arr && arr.length ? arr[arr.length - 1] : null), c = D.comparativo || {}, O = D.operacion || {};
    const de = (b, k) => { const f = (c[b] || []).find((x) => x.k === k); return f ? f.d.f : null; };
    return [["Despacho programado y costo marginal", O.costo_marginal && O.costo_marginal.ultimo_despacho],
      ["Embalses y aportes", de("operativa", "embalse")], ["Intercambios con Ecuador", O.intercambios && O.intercambios.ultimo],
      ["Demanda del SIN", de("operativa", "demanda")], ["Precio de bolsa y generación", D.meta.corte_diario_iso],
      ["Compras y ventas en bolsa", D.bolsa_dia && ult(D.bolsa_dia.x)], ["Costo de restricciones", de("comercial", "restricciones")]].filter(([, f]) => f);
  }
  function embCP() {   // rango de los escenarios del CND para el último día de su proyección de corto plazo
    const E = ((D.proyecciones || {}).corto || {}).embalse;
    if (!E || !E.x || !E.x.length) return null;
    const v = Object.values(E.casos).map((c) => c[c.length - 1]).filter(hay);
    if (!v.length) return null;
    const lo = Math.min(...v), hi = Math.max(...v);
    return { f: E.x[E.x.length - 1], txt: lo === hi ? G.fmt(lo, 1) : `${G.fmt(lo, 1)} a ${G.fmt(hi, 1)}` };
  }
  function rangoDiario() {
    const f = fechasDiarias().map(([, x]) => x).sort();
    if (!f.length) return D.meta.corte_diario;
    const d = (iso) => new Date(iso + "T12:00"), a = d(f[0]), b = d(f[f.length - 1]);
    return a.getMonth() === b.getMonth() ? `${a.getDate()} al ${b.getDate()} de ${MESES_L[b.getMonth()]}` : `${diaLargo(f[0]).replace(/ de \d{4}$/, "")} al ${diaLargo(f[f.length - 1]).replace(/ de \d{4}$/, "")}`;
  }

  function textos() {
    const m = D.meta;
    // portada: el titular es el mes cerrado; debajo, un resumen por banda de tiempo con su propia fecha
    const pm = D.precio.mensual, ip = pm.actual.length - 1, dm = D.demanda, id = dm.var.length - 1;
    const kEsc = (D.precio.kpis || []).find((x) => /escasez/i.test(x.rotulo));
    $("portada-titular").textContent = `Mes cerrado: bolsa en ${G.fmt(pm.actual[ip], 0)} $/kWh en ${m.mes}` +
      (kEsc ? `, ${kEsc.valor}% del precio de escasez de activación.` : ".");
    const kpi = (re) => (D.kpis || []).find((x) => re.test(x.rotulo));
    const kFwd = kpi(/^Contratos con entrega futura/), kCob = kpi(/^Cobertura/), u = D.ultimo_dia || {};
    const fut = m.futuro || (D.sicep && D.sicep.x ? { desde: D.sicep.x[0], publicacion: D.sicep.publicacion } : {});
    const signo = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + G.fmt(Math.abs(v), 1);
    const sinAnio = (iso) => diaCorto(iso).replace(/ de \d{4}$/, "").replace(/ \d{4}$/, "");
    const hoyIso = new Date(Date.now() - 5 * 3600e3).toISOString().slice(0, 10);
    const filas = (rs) => `<div class="tiempo__filas">${rs.filter(Boolean).map(([t, f]) => `<div><span>${esc(t)}</span><strong>${esc(f)}</strong></div>`).join("")}</div>`;
    // tres tarjetas, una por banda de tiempo, en el mismo orden de la página: lo reciente, lo cerrado y lo que viene
    const P = D.proyecciones || {}, cpE = (P.corto || {}).embalse, mpR = (P.mediano || {}).reservas;
    const ultX = (o) => (o && o.x && o.x.length ? o.x[o.x.length - 1] : null);
    const mesAnio = (c) => { const [mm, aa] = c.split("-"); return `${mm} 20${aa}`; };
    const mesCorto = (iso) => { const [a, mm] = iso.split("-"); return `${Object.keys(MES_C)[+mm - 1]} ${a}`; };
    const finSicep = D.sicep && D.sicep.x && D.sicep.x.length ? D.sicep.x[D.sicep.x.length - 1] : null;
    const finUpme = D.demanda && D.demanda.upme && D.demanda.upme.x ? D.demanda.upme.x[D.demanda.upme.x.length - 1] : null;
    const anioFin = [finSicep, finUpme].filter(Boolean).map((c) => +("20" + c.split("-")[1])).concat(mpR ? [+ultX(mpR).slice(0, 4)] : []);
    $("tiempos").innerHTML = [
      `<a class="tiempo tiempo--diario" href="#diario"><span class="tiempo__rotulo">Operación diaria</span><span class="tiempo__fecha">${esc(rangoDiario())}</span>` +
        filas(fechasDiarias().map(([t, f]) => [t, f >= hoyIso ? "hoy" : sinAnio(f)])) + "</a>",
      `<a class="tiempo tiempo--mes" href="#mes"><span class="tiempo__rotulo">Mes cerrado</span><span class="tiempo__fecha">${esc(mesLargo(m.corte_tx_iso).toLowerCase())}</span>` +
        `<p>Liquidación del ASIC (TX) del mes, frente al mismo mes del año anterior y a los últimos 12 meses.</p></a>`,
      `<a class="tiempo tiempo--futuro" href="#futuro"><span class="tiempo__rotulo">Proyecciones</span><span class="tiempo__fecha">${anioFin.length ? `corto plazo a ${Math.max(...anioFin)}` : "próximos meses"}</span>` +
        filas([cpE && ["Corto plazo del CND", `hasta ${sinAnio(ultX(cpE))}`], mpR && ["Mediano plazo energético", `hasta ${mesCorto(ultX(mpR))}`],
          finSicep && ["Contratos con entrega futura", `hasta ${mesAnio(finSicep)}`], finUpme && ["Escenarios de demanda de la UPME", `hasta ${mesAnio(finUpme)}`]]) + "</a>",
    ].join("");
    // resumen: cinco cifras, cada una con su fecha
    const esc_ = ((D.comparativo || {}).comercial || []).find((f) => f.k === "escasez");
    const pctEsc = hay(u.precio) && esc_ && esc_.d.v ? (u.precio / esc_.d.v) * 100 : null;
    const riesgo = u.estatuto && !/normal/i.test(u.estatuto);
    const celda = (rot, val, uni, nota, cls) => `<div class="presidencia__celda"><span class="presidencia__rotulo">${esc(rot)}</span>` +
      `<span class="presidencia__valor${cls ? " " + cls : ""}">${esc(val)}${uni ? `<small>${esc(uni)}</small>` : ""}</span><span class="presidencia__nota">${esc(nota)}</span></div>`;
    $("presidencia").innerHTML = [
      hay(u.precio) && celda("Precio de bolsa", G.fmt(u.precio, 1), " $/kWh", `${diaLargo(m.corte_diario_iso)}` + (hay(pctEsc) ? `; ${G.fmt(pctEsc, 0)}% del precio de escasez de activación` : "")),
      hay(u.embalse) && celda("Embalses del SIN", G.fmt(u.embalse, 1), " %", `volumen útil, ${u.embalse_fecha}`),
      u.estatuto && celda("Estatuto de desabastecimiento", u.estatuto, "", `condición del sistema, ${u.estatuto_fecha}`, riesgo ? "presidencia__valor--alerta" : ""),
      hay(dm.var[id]) && celda("Demanda del SIN", signo(dm.var[id]), " %", `${m.mes} frente al año anterior; ${G.fmt(dm.actual[id], 0)} GWh`),
      kCob && celda("Cobertura con contratos", kCob.valor, " %", `demanda comercial, ${m.mes}`),
    ].filter(Boolean).join("");
    const fallas = m.fallas || [];
    if (fallas.length) $("contexto").textContent += " Algunas consultas no respondieron en esta actualización; ver Metodología.";
    document.querySelectorAll("[data-titular]").forEach((h) => { if (h.id !== "hallazgo-agentes") h.textContent = D.titulares[h.dataset.titular] || ""; });
    $("pie-texto").textContent = `Fuente: XM, API Sinergox (servapibi.xm.com.co) y SIMEM (simem.co). Periodo disponible: ${m.periodo}. ` +
      `Actualizado automáticamente el ${m.generado}, hora de Colombia.`;
    $("cap-est-precio").textContent = `Precio de bolsa por mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores ($/kWh)`;
    $("cap-est-embalse").textContent = `Volumen útil al cierre de cada mes: ${D.estacionalidad.anio} frente a los ${m.anios_historia} años anteriores (%)`;
    const inc = m.incompletos || [], sinAg = m.embalses_sin_agente || [];
    const rev = m.mes_sostenido ? (m.revision_tx || []).filter((x) => x.mes === m.mes) : [];
    $("incompletos").innerHTML = (rev.length
      ? `XM volvió a publicar con días faltantes el mes de ${esc(m.mes)}, que ya se había mostrado cerrado; la página lo mantiene ` +
        "y deja sin dato mensual las series afectadas hasta que XM las complete: " +
        rev.map((x) => `${esc(x.metrica)} (${x.fechas_faltantes.length <= 6 ? x.fechas_faltantes.map((f) => esc(diaLargo(f))).join(", ") : x.fechas_faltantes.length + " días"})`).join("; ") + ". "
      : "") + (inc.length
      ? "Meses cerrados que llegaron con días faltantes en la respuesta de XM y que por eso se muestran sin dato: " +
        inc.map((x) => `${esc(x.metrica)}, ${esc(x.mes)} (${x.dias} de ${x.dias_mes} días)`).join("; ") + "."
      : "En esta actualización llegaron completos todos los meses cerrados que se muestran.") +
      (fallas.length
        ? " Consultas que no respondieron tras los reintentos (el vacío es de la descarga, no de XM): " +
          fallas.map((x) => `${esc(x.fuente)} ${esc(x.metrica)}, ${esc(x.desde)} a ${esc(x.hasta)}`).join("; ") + "."
        : "") +
      (sinAg.length ? ` Embalses sin agente asignado en la tabla del portal: ${sinAg.map(esc).join(", ")}.` : "");
    const k = $("kpis"); k.innerHTML = ""; D.kpis.filter((x) => x.horizonte !== "futuro").forEach((x) => k.appendChild(indicador(x)));
    $("kpis-precio").innerHTML = D.precio.kpis.map((x) =>
      `<div><dt>${esc(x.rotulo)}</dt><dd>${esc(x.valor)}<small>${esc(x.unidad)}</small></dd><p>${esc(x.variacion)}</p></div>`).join("");
  }

  function estatuto() {
    const em = D.embalses, e = $("estatuto");
    if (!em.condicion) return;
    e.hidden = false;
    e.innerHTML = `Resultado de la evaluación del Estatuto para Situaciones de Riesgo de Desabastecimiento` +
      `${em.condicion_fecha ? ` del ${esc(em.condicion_fecha)}` : ""} (SIMEM): <b>${esc(em.condicion)}</b>`;
  }

  // ---------------- explorador de agentes
  function agentes(C) {
    const sa = $("f-actividad");
    if (!sa.dataset.listo) {
      [...new Set((D.agentes || []).map((a) => a.a))].sort().forEach((t) => { const o = document.createElement("option"); o.value = o.textContent = t; sa.appendChild(o); });
      sa.dataset.listo = "1";
    }
    const met = $("f-metrica").value, act = sa.value, nivel = $("f-nivel").value;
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
    const conDato = ultimos(D.generacion.x.map((_, i) => (D.agentes || []).some((a) => a[met] && a[met][i] !== null && a[met][i] !== undefined)));
    const sinDato = conDato.filter((v) => !v).length;
    $("cap-agentes").textContent = `${nivel === "g" ? "Grupos por prefijo de código SIC" : "Agentes"} por ${VARIABLE[met]} en los últimos ${S.periodo} meses (GWh y participación)` +
      (sinDato ? `; ${sinDato} ${sinDato === 1 ? "mes queda" : "meses quedan"} fuera por datos incompletos de XM` : "");
    $("concentracion").innerHTML = [
      ["Total del periodo", G.fmt(total, 0), "GWh", act ? `Solo actividad de ${act.toLowerCase()}` : "Todas las actividades"],
      ["Índice HHI por prefijo de código SIC", G.fmt(hhi, 0), "", "Suma de los cuadrados de las participaciones (0 a 10.000)"],
      ["Participación de los 3 mayores prefijos", G.fmt(cr3, 1), "%", `${filas.length} ${nivel === "g" ? "grupos" : "agentes"} con ${VARIABLE[met]} en el periodo`],
    ].map(([t, v, u, p]) => `<div><dt>${t}</dt><dd>${v}<small>${u}</small></dd><p>${p}</p></div>`).join("");
    const lider = filas[0];
    $("hallazgo-agentes").textContent = lider
      ? `En los últimos ${S.periodo} meses, los 3 mayores grupos (por prefijo de código SIC) concentran ${G.fmt(cr3, 0)}% de ${VARIABLE_ART[met]}` +
        ` (HHI ${G.fmt(hhi, 0)}); ${lider.n} lidera con ${G.fmt(lider.part, 1)}%.`
      : "No hay datos para la selección.";
  }

  // ---------------- tablas con filtros
  function opcionesTec(sel, lista) {
    if (sel.dataset.listo) return;
    [...new Set(lista.map((p) => p.tec))].sort().forEach((t) => { const o = document.createElement("option"); o.value = o.textContent = t; sel.appendChild(o); });
    sel.dataset.listo = "1";
  }
  const coincide = (p, q) => !q || p.n.toLowerCase().includes(q) || (p.ag || "").toLowerCase().includes(q) || p.c.toLowerCase().includes(q);

  function tablaSeguridad() {
    const pl = (D.seguridad && D.seguridad.plantas) || [];
    opcionesTec($("fs-tec"), pl);
    const tec = $("fs-tec").value, q = $("fs-buscar").value.trim().toLowerCase();
    const base = pl.filter((p) => !tec || p.tec === tec).map((p) => ({ c: p.c, n: p.n, ag: p.ag, tec: p.tec, gwh: suma(p.gwh) })).filter((p) => p.gwh > 0);
    const total = base.reduce((a, b) => a + b.gwh, 0);
    base.forEach((f) => (f.part = total ? (f.gwh / total) * 100 : 0));
    const filas = base.filter((p) => coincide(p, q));
    $("cap-seguridad").textContent = `Generación de seguridad por planta en los últimos ${S.periodo} meses: ${G.fmt(total, 1)} GWh en ${base.length} plantas` +
      (tec ? `, ${tec.toLowerCase()}` : "") + "; participación sobre ese total";
    G.tabla($("t-seguridad"), [
      { k: "n", t: "Planta" }, { k: "ag", t: "Agente" }, { k: "tec", t: "Tecnología" },
      { k: "gwh", t: "Seguridad (GWh)", num: true, dec: 1 }, { k: "part", t: "Participación (%)", num: true, dec: 1 }],
      filas, { vacio: pl.length ? "Ninguna planta coincide con los filtros." : "Este dato aparecerá con la próxima actualización." });
  }

  function tablaDisponibilidad() {
    const pl = (D.disponibilidad && D.disponibilidad.plantas) || [];
    opcionesTec($("fd-tec"), pl);
    const tec = $("fd-tec").value, q = $("fd-buscar").value.trim().toLowerCase();
    const filas = pl.filter((p) => (!tec || p.tec === tec) && coincide(p, q)).map((p) => {
      const d = prom(p.disp);
      return { c: p.c, n: p.n, ag: p.ag, tec: p.tec, cap: p.cap, disp: d, pct: d !== null && p.cap ? (d / p.cap) * 100 : null, gen: suma(p.gen) };
    });
    const fc = D.disponibilidad && D.disponibilidad.cap_fecha;
    $("cap-disp").textContent = `Disponibilidad real promedio por planta en los últimos ${S.periodo} meses (${filas.length} plantas)` +
      (fc ? `; capacidad efectiva neta al ${fc}` : "");
    const cols = [
      { k: "n", t: "Planta" }, { k: "ag", t: "Agente" }, { k: "tec", t: "Tecnología" },
      { k: "cap", t: "Capacidad efectiva neta (MW)", num: true, dec: 1 },
      { k: "disp", t: "Disponibilidad (MW)", num: true, dec: 1 },
      { k: "pct", t: "Disp. ÷ cap. (%)", num: true, dec: 1 },
      { k: "gen", t: "Generación (GWh)", num: true, dec: 1 }];
    let elegida = S.planta;
    if (!filas.some((f) => f.c === elegida)) elegida = filas.length ? [...filas].sort((a, b) => (b.cap || 0) - (a.cap || 0))[0].c : null;
    G.tabla($("t-disponibilidad"), cols, filas, { orden: { k: "cap", desc: true }, elegida, alElegir: (f) => { S.planta = f.c; tablaDisponibilidad(); },
               vacio: pl.length ? "Ninguna planta coincide con los filtros." : "Este dato aparecerá con la próxima actualización." });
    plantaElegida(elegida);
  }

  function plantaElegida(c) {
    const pl = ((D.disponibilidad && D.disponibilidad.plantas) || []).find((p) => p.c === c);
    const C = paleta();
    if (!pl) { G.vacio($("g-disp-planta"), "Elija una planta en la tabla."); return; }
    $("cap-disp-planta").textContent = `Disponibilidad real de ${pl.n} (${pl.ag}, ${pl.tec.toLowerCase()}) en MW`;
    G.dibujar($("g-disp-planta"), { x: ultimos(D.disponibilidad.x), dec: 1, suf: " MW", series: [
      { n: "Disponibilidad real promedio", v: ultimos(pl.disp), c: C.azul, tipo: "barra" },
      { n: "Capacidad efectiva neta (dato más reciente)", v: ultimos(pl.disp).map(() => pl.cap), c: C.navy, tipo: "linea", dash: true, grosor: 1.5 }] });
  }

  // ---------------- últimos días (series diarias)
  const ventana = (arr) => (arr || []).slice(-S.ventana);
  const promV = (v) => { const x = ventana(v).filter((y) => y !== null && y !== undefined); return x.length ? x.reduce((a, b) => a + b, 0) / x.length : null; };
  const ultimoV = (v) => { const x = ventana(v); for (let i = x.length - 1; i >= 0; i--) if (x[i] !== null && x[i] !== undefined) return x[i]; return null; };
  const hay = (v) => v !== null && v !== undefined;
  const sumaV = (v) => { const x = ventana(v).filter(hay); return x.length ? x.reduce((a, b) => a + b, 0) : null; };

  function reciente() {
    const R = D.reciente, C = paleta();
    const cv = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    if (!R) {
      ["g-r-disp-tec", "g-r-gen-tec", "g-r-planta", "g-r-precio", "g-r-demanda", "g-r-hidro", "t-r-plantas"].forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización."));
      $("dia").hidden = true;
      return;
    }
    const x = ventana(R.x), u = R.ultimo || {}, tec = $("fr-tec").value, q = $("fr-buscar").value.trim().toLowerCase();
    if (!S.dia || !x.includes(S.dia)) S.dia = ultimaFechaCon(R.precio, x);
    const L = (n, v, c, extra) => Object.assign({ n, v: ventana(v), c, tipo: "linea" }, extra || {});
    const B = (n, v, c, extra) => Object.assign({ n, v: ventana(v), c, tipo: "barra" }, extra || {});
    const corto = (t) => (t ? t.replace(/ de (\d{4})$/, "") : "sin dato");
    $("reciente-corte").textContent = `Último día publicado por XM: precio de bolsa ${corto(u.precio)}, embalses ${corto(u.embalse)}, ` +
      `disponibilidad por planta ${corto(u.disponibilidad)}, generación por planta ${corto(u.gen_recurso)}. Los días sin publicación se muestran vacíos.`;

    // tecnologías: disponibilidad y generación
    const tecs = [...new Set((R.plantas || []).map((p) => p.tec).concat(Object.keys(R.gen_tec || {})))].sort();
    const sel = $("fr-tec");
    if (!sel.dataset.listo) { tecs.forEach((t) => { const o = document.createElement("option"); o.value = o.textContent = t; sel.appendChild(o); }); sel.dataset.listo = "1"; }
    const elegidas = (obj) => Object.entries(obj || {}).filter(([t]) => !tec || t === tec);
    const sufTec = tec ? `, ${tec.toLowerCase()}` : "";
    $("cap-r-disp-tec").textContent = `Disponibilidad real diaria por tecnología${sufTec} (MW)`;
    $("cap-r-gen-tec").textContent = `Generación real diaria por tecnología${sufTec} (GWh)`;
    const dt = elegidas(R.disp_tec), gt = elegidas(R.gen_tec);
    dt.length ? G.dibujar($("g-r-disp-tec"), { x, fechas: true, apiladas: true, dec: 0, suf: " MW", series: dt.map(([t, v]) => B(t, v, cv(TEC_COLOR[t] || "--gris-suave"))) })
              : G.vacio($("g-r-disp-tec"), tec ? `XM no publica disponibilidad real (DispoReal) de plantas de tecnología ${tec.toLowerCase()} en esta serie.` : "XM no publicó disponibilidad por planta para estos días.");
    gt.length ? G.dibujar($("g-r-gen-tec"), { x, fechas: true, apiladas: true, dec: 1, suf: " GWh", series: gt.map(([t, v]) => B(t, v, cv(TEC_COLOR[t] || "--gris-suave"))) })
              : G.vacio($("g-r-gen-tec"), "XM no publicó generación por planta para estos días.");

    // tabla por planta
    const pl = R.plantas || [];
    const filas = pl.filter((p) => (!tec || p.tec === tec) && coincide(p, q)).map((p) => {
      const d = promV(p.disp);
      return { c: p.c, n: p.n, ag: p.ag, tec: p.tec, cap: p.cap, ult: ultimoV(p.disp), disp: d,
               pct: d !== null && p.cap ? (d / p.cap) * 100 : null, gen: promV(p.gen), seg: sumaV(p.seg) };
    });
    let elegidaR = S.plantaR;
    if (!filas.some((f) => f.c === elegidaR)) elegidaR = filas.length ? [...filas].sort((a, b) => (b.cap || 0) - (a.cap || 0))[0].c : null;
    $("cap-r-plantas").textContent = `Disponibilidad diaria por planta en los últimos ${S.ventana} días (${filas.length} plantas; MW salvo seguridad en GWh)` +
      (u.capacidad ? `; capacidad efectiva neta al ${u.capacidad}` : "");
    G.tabla($("t-r-plantas"), [
      { k: "n", t: "Planta" }, { k: "ag", t: "Agente" }, { k: "tec", t: "Tecnología" },
      { k: "cap", t: "Capacidad efectiva neta", num: true, dec: 1 },
      { k: "ult", t: "Disp. último día", num: true, dec: 1 },
      { k: "disp", t: "Disp. promedio", num: true, dec: 1 },
      { k: "pct", t: "Disp. ÷ cap. (%)", num: true, dec: 1 },
      { k: "gen", t: "Gen. promedio", num: true, dec: 1 },
      { k: "seg", t: "Seguridad (GWh)", num: true, dec: 2 }],
      filas, { orden: { k: "cap", desc: true }, elegida: elegidaR, alElegir: (f) => { S.plantaR = f.c; reciente(); },
               vacio: pl.length ? "Ninguna planta coincide con los filtros." : "XM no publicó disponibilidad por planta para estos días." });
    const p = pl.find((y) => y.c === elegidaR);
    if (p) {
      $("cap-r-planta").textContent = `${p.n} (${p.ag}, ${p.tec.toLowerCase()}): disponibilidad real y generación promedio diarias (MW)`;
      G.dibujar($("g-r-planta"), { x, fechas: true, dec: 1, suf: " MW", series: [
        B("Disponibilidad real promedio", p.disp, C.azul), L("Generación promedio (energía del día ÷ 24 h)", p.gen, C.navy, { grosor: 2 }),
        ...(p.cap ? [L("Capacidad efectiva neta (dato más reciente)", p.disp.map(() => p.cap), C.gris, { dash: true, grosor: 1.3 })] : [])] });
    } else G.vacio($("g-r-planta"), "Elija una planta en la tabla.");

    // sistema
    const clic = { marca: x.indexOf(S.dia), alElegir: (i) => { S.dia = x[i]; reciente(); $("dia").scrollIntoView({ behavior: "smooth", block: "start" }); } };
    G.dibujar($("g-r-precio"), { ...clic, x, fechas: true, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio de bolsa", R.precio, C.azul, { grosor: 2.2 }), L("Máximo horario", R.max_h, C.claro, { grosor: 1 }),
      ...Object.entries((D.escasez && D.escasez.nombres) || {}).map(([m, n]) => L(n, (R.escasez || {})[m], cv(ESC_COLOR[m] || "--gris-suave"), { dash: ESC_DASH[m] || true, grosor: 1.5 }))] });
    G.dibujar($("g-r-demanda"), { ...clic, x, fechas: true, cero: false, dec: 1, suf: " GWh", series: [
      L("Demanda del SIN", R.demanda, C.azul, { grosor: 2.2 }), L("Generación real", R.generacion, C.navy, { grosor: 1.5, dash: true })] });
    G.dibujar($("g-r-hidro"), { ...clic, x, fechas: true, dec: 1, suf: "%", dec2: 0, suf2: "%", series: [
      Object.assign(L("Volumen útil de los embalses (%)", R.embalse, C.azul, { grosor: 2 }), { tipo: "area", relleno: C.area, opacidad: 0.9, min: 0 }),
      L("Aportes hídricos (% de la media histórica, eje derecho)", R.aportes_pct, C.navy, { eje: 2, grosor: 1.6 })] });
    diaDetalle();
  }

  // ---------------- detalle de un día frente a los 7 días anteriores
  function ultimaFechaCon(v, x) {
    const w = ventana(v);
    for (let i = w.length - 1; i >= 0; i--) if (w[i] !== null && w[i] !== undefined) return x[i];
    return x[x.length - 1];
  }
  const ref7 = (v, i) => { if (i < 7) return null; const a = (v || []).slice(i - 7, i).filter(hay); return a.length ? a.reduce((p, q) => p + q, 0) / a.length : null; };
  const sumaTec = (obj, i) => { const vs = Object.values(obj || {}).map((v) => v[i]).filter(hay); return vs.length ? vs.reduce((a, b) => a + b, 0) : null; };
  const firmar = (v, dec) => (hay(v) ? (v > 0 ? "+" : v < 0 ? "−" : "") + G.fmt(Math.abs(v), dec) : null);

  function diaDetalle() {
    const R = D.reciente, C = paleta(), xw = ventana(R.x);
    const sel = $("dia-fecha"), largo = (f) => new Date(f + "T12:00").toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    sel.innerHTML = [...xw].reverse().map((f) => `<option value="${f}"${f === S.dia ? " selected" : ""}>${largo(f)}</option>`).join("");
    const i = R.x.indexOf(S.dia);
    if (i < 0) return;
    const tec = $("fr-tec").value, q = $("fr-buscar").value.trim().toLowerCase();
    const p = R.precio[i], pr = ref7(R.precio, i);
    $("dia-titulo").textContent = `Detalle del ${largo(S.dia)}`;

    // tabla de variables del día frente a la referencia
    const fila = (n, v, dec, u) => {
      const d = v ? v[i] : null, r = ref7(v, i);
      const pct = u && u.startsWith("%");      // variación de un porcentaje: se lee en la diferencia (p. p.), no en %
      return { n: `${n}${u ? ` (${u})` : ""}`, d, r, dif: hay(d) && hay(r) ? d - r : null,
               var: !pct && hay(d) && hay(r) && r ? ((d - r) / Math.abs(r)) * 100 : null, dec };
    };
    const totDisp = R.x.map((_, k) => sumaTec(R.disp_tec, k));
    const filas = [
      fila("Precio de bolsa promedio", R.precio, 1, "$/kWh"), fila("Precio de bolsa máximo horario", R.max_h, 1, "$/kWh"),
      fila("Precio de escasez de activación", (R.escasez || {}).PrecEscaAct, 1, "$/kWh"),
      fila("Demanda del SIN", R.demanda, 1, "GWh"), fila("Generación real", R.generacion, 1, "GWh"),
      fila("Aportes hídricos", R.aportes_pct, 0, "% de la media"), fila("Volumen útil de los embalses", R.embalse, 1, "% del volumen útil"),
      fila("Disponibilidad real total", totDisp, 0, "MW"),
      ...Object.entries(R.disp_tec || {}).map(([t, v]) => fila(`Disponibilidad ${t.toLowerCase()}`, v, 0, "MW")),
      ...Object.entries(R.gen_tec || {}).map(([t, v]) => fila(`Generación ${t.toLowerCase()}`, v, 1, "GWh")),
      fila("Generación de seguridad", R.seg_total, 2, "GWh"),
    ].filter((f) => hay(f.d) || hay(f.r));
    filas.forEach((f, k) => (f.pos = k));
    const cols = [{ k: "n", t: "Variable" }, { k: "d", t: "Día", num: true, decFila: true }, { k: "r", t: "Prom. 7 días anteriores", num: true, decFila: true },
                  { k: "dif", t: "Diferencia", num: true, decFila: true }, { k: "var", t: "Var. (%)", num: true, dec: 1 }];
    G.tabla($("t-d-cambios"), cols, filas, { orden: { k: "pos", desc: false }, vacio: "XM no publicó datos para este día." });
    $("cap-d-cambios").textContent = hay(p) && hay(pr)
      ? `Precio de bolsa de ${G.fmt(p, 1)} $/kWh, ${firmar(p - pr, 1)} $/kWh (${firmar(((p - pr) / pr) * 100, 1)}%) frente al promedio de los 7 días anteriores`
      : "Variables del día frente al promedio de los 7 días anteriores";

    // curva horaria
    const ph = (R.precio_horario || {})[S.dia], gh = (R.gen_horaria || {})[S.dia];
    const previos = i >= 7 ? R.x.slice(i - 7, i).map((f) => (R.precio_horario || {})[f]).filter(Boolean) : [];
    const promH = previos.length ? Array.from({ length: 24 }, (_, h) => { const v = previos.map((d) => d[h]).filter(hay); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; }) : null;
    $("cap-d-horas").textContent = "Precio de bolsa y máximo precio de oferta nacional por hora del día ($/kWh), y generación horaria del SIN";
    const mo = (R.max_oferta_horaria || {})[S.dia];
    if (ph) {
      const xs = ph.map((_, h) => String(h + 1));
      G.dibujar($("g-d-horas"), { x: xs, rotuloX: "Hora", cero: false, dec: 1, suf: " $/kWh", dec2: 0, suf2: " MW", series: [
        { n: "Precio de bolsa del día", v: ph, c: C.azul, tipo: "linea", grosor: 2.4 },
        ...(mo ? [{ n: "Máximo precio de oferta nacional (MaxPrecOferNal)", v: mo, c: C.rojo, tipo: "linea", dash: true, grosor: 1.2 }] : []),
        ...(promH ? [{ n: "Promedio por hora de los 7 días anteriores", v: promH, c: C.navy, tipo: "linea", dash: true, grosor: 1.4 }] : []),
        ...(gh ? [{ n: "Generación del SIN (MW, eje derecho)", v: gh, c: C.claro, tipo: "linea", eje: 2, grosor: 1.2 }] : [])] });
    } else G.vacio($("g-d-horas"), "XM no publicó precios horarios para este día.");

    // plantas con mayor cambio de disponibilidad
    const pl = (R.plantas || []).filter((y) => (!tec || y.tec === tec) && coincide(y, q));
    const cambios = pl.map((y) => ({ y, d: y.disp[i], r: ref7(y.disp, i) })).filter((c) => hay(c.d) && hay(c.r) && Math.abs(c.d - c.r) >= 0.5)
      .map((c) => ({ ...c, dif: c.d - c.r })).sort((a, b) => Math.abs(b.dif) - Math.abs(a.dif)).slice(0, 12);
    $("cap-d-disp").textContent = `Las 12 plantas con mayor cambio de disponibilidad frente al promedio de los 7 días anteriores (MW; cambios de 0,5 MW o más)${tec ? `, ${tec.toLowerCase()}` : ""}`;
    G.horizontal($("g-d-disp"), cambios.map((c) => ({ nombre: c.y.n, detalle: `${c.y.ag}, ${c.y.tec.toLowerCase()}`, valor: Math.abs(c.dif),
      color: c.dif < 0 ? C.navy : C.celeste, csv: +c.dif.toFixed(1), texto: `${firmar(c.dif, 1)} MW (de ${G.fmt(c.r, 1)} a ${G.fmt(c.d, 1)})` })),
      { csvValor: "Diferencia frente al promedio de 7 días (MW)", vacio: "Sin cambios de disponibilidad de 0,5 MW o más para la selección." });

    // precios de oferta
    $("cap-d-ofertas").textContent = `Precio de oferta de despacho, promedio de las horas del día${tec ? `, ${tec.toLowerCase()}` : ""} ($/kWh); precio de bolsa promedio del día: ${hay(p) ? G.fmt(p, 1) : "sin dato"}`;
    const ofs = pl.filter((y) => y.ofe && hay(y.ofe[i])).map((y) => ({ c: y.c, n: y.n, ag: y.ag, tec: y.tec, o: y.ofe[i], dp: hay(p) ? y.ofe[i] - p : null, d: y.disp[i], g: y.gen[i] }));
    G.tabla($("t-d-ofertas"), [{ k: "n", t: "Planta" }, { k: "tec", t: "Tecnología" }, { k: "o", t: "Oferta ($/kWh)", num: true, dec: 1 },
      { k: "dp", t: "Oferta − bolsa", num: true, dec: 1 },
      { k: "d", t: "Disp. (MW)", num: true, dec: 1 }, { k: "g", t: "Gen. prom. (MW)", num: true, dec: 1 }],
      ofs, { orden: { k: "o", desc: true }, vacio: R.con_ofertas ? "Ninguna planta con oferta coincide con los filtros." : "La API de XM no entregó precios de oferta para estos días." });
  }

  // ---------------- seguimiento a la generación térmica despachada centralmente
  const COMB_COLOR = { "Carbón": "--carbon", "Gas": "--azul-medio", "Líquidos": "--ambar", "Biomasa": "--verde", "Térmica sin clasificar": "--gris-suave" };
  function termicas() {
    const T = D.termicas, C = paleta();
    const cv = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    const ids = ["g-t-seguimiento", "g-t-merito", "g-t-conteo", "t-termicas"];
    if (!T || !T.x || !T.x.length) { ids.forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización.")); return; }
    const n = Math.min(S.ventana, T.x.length), cut = (v) => (v || []).slice(-n), x = cut(T.x);
    const sel = $("ft-comb");
    if (!sel.dataset.listo) { [...new Set(T.plantas.map((p) => p.comb))].sort().forEach((t) => { const o = document.createElement("option"); o.value = o.textContent = t; sel.appendChild(o); }); sel.dataset.listo = "1"; }
    const comb = sel.value, q = $("ft-buscar").value.trim().toLowerCase(), filtrado = !!(comb || q);
    const pl = T.plantas.filter((p) => (!comb || p.comb === comb) && coincide(p, q));
    const sumaDia = (k) => x.map((_, i) => { const v = pl.map((p) => cut(p[k])[i]).filter(hay); return v.length ? v.reduce((a, b) => a + b, 0) : null; });
    const cuenta = (k) => x.map((_, i) => { const v = pl.map((p) => cut(p[k])[i]); return v.some(hay) ? v.filter((y) => hay(y) && y > 0).length : null; });
    const real = sumaDia("gen"), ideal = sumaDia("ideal"), fm = sumaDia("fm"), prog = sumaDia("prog");
    const merito = real.map((v, i) => (hay(v) && hay(fm[i]) ? v - fm[i] : null));
    const pctMerito = real.map((v, i) => (hay(merito[i]) && v ? (merito[i] / v) * 100 : null));
    // sin filtros se usan los conteos calculados con los datos sin redondear
    const nGen = filtrado ? cuenta("gen") : cut(T.n_generando), nFm = filtrado ? cuenta("fm") : cut(T.n_fuera_merito), nIdeal = filtrado ? cuenta("ideal") : cut(T.n_ideal);
    const sufF = comb ? `, ${comb.toLowerCase()}` : "", sufQ = q ? `, búsqueda «${q}»` : "";
    const L = (nn, v, c, ex) => Object.assign({ n: nn, v, c, tipo: "linea" }, ex || {});
    const B = (nn, v, c) => ({ n: nn, v, c, tipo: "barra" });

    // seguimiento: generación por combustible frente a programación, disponibilidad, capacidad, ENFICC y OEF
    const porComb = {};
    pl.forEach((p) => { (porComb[p.comb] ||= x.map(() => null)); cut(p.gen).forEach((v, i) => { if (hay(v)) porComb[p.comb][i] = (porComb[p.comb][i] || 0) + v; }); });
    const series = Object.entries(porComb).sort().map(([c, v]) => B(c, v, cv(COMB_COLOR[c] || "--gris-suave")));
    series.push(L("Generación programada en el despacho", prog, C.navy, { grosor: 1.6 }));
    if (!filtrado) series.push(L("Disponibilidad real", cut(T.disponibilidad), C.rojo, { grosor: 1.4 }),
      L("Capacidad efectiva neta", cut(T.capacidad), C.celeste, { grosor: 1.4 }),
      L("ENFICC", cut(T.enficc), C.verde, { dash: true, grosor: 1.3 }), L("OEF", cut(T.oef), C.gris, { dash: true, grosor: 1.3 }));
    $("cap-t-seguimiento").textContent = `Generación térmica diaria por combustible frente a la programación del despacho${filtrado ? "" : ", la disponibilidad real, la capacidad efectiva neta, la ENFICC y la OEF"} (GWh-día)${sufF}${sufQ}` +
      (filtrado ? ". Disponibilidad, capacidad, ENFICC y OEF solo se muestran sin filtros." : "");
    G.dibujar($("g-t-seguimiento"), { x, fechas: true, apiladas: true, dec: 1, suf: " GWh", series });

    // real (en mérito y fuera de mérito) frente a la ideal
    $("cap-t-merito").textContent = `Generación térmica real en mérito y fuera de mérito frente a la ideal (GWh-día)${sufF}${sufQ}`;
    G.dibujar($("g-t-merito"), { x, fechas: true, apiladas: true, dec: 1, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Generación en mérito", merito, C.azul), B("Generación fuera de mérito", fm, C.claro),
      L("Generación ideal", ideal, C.navy, { grosor: 2 }),
      L("Generación real en mérito (% de la real, eje derecho)", pctMerito, C.verde, { eje: 2, grosor: 1.6 })] });

    // número de plantas
    $("cap-t-conteo").textContent = `Número de plantas térmicas por día${sufF}${sufQ}`;
    G.dibujar($("g-t-conteo"), { x, fechas: true, dec: 0, suf: " plantas", series: [
      L("Con generación real", nGen, C.azul, { grosor: 2.2 }), L("En el despacho ideal", nIdeal, C.navy, { dash: true, grosor: 1.5 }),
      L("Con generación fuera de mérito", nFm, C.rojo, { grosor: 1.5 }),
      ...(filtrado ? [] : [L("Con disponibilidad real", cut(T.n_disponibles), C.gris, { grosor: 1.2 })])] });

    // cifras del último día publicado y del promedio de la ventana
    let u = nGen.length - 1; while (u >= 0 && !hay(nGen[u])) u--;
    const dia = u >= 0 ? new Date(x[u] + "T12:00").toLocaleDateString("es-CO", { day: "numeric", month: "long" }) : "";
    const prom_ = (v) => { const a = v.filter(hay); return a.length ? a.reduce((p, q2) => p + q2, 0) / a.length : null; };
    const cif = u < 0 ? [] : [
      [`Térmicas con generación el ${dia}`, G.fmt(nGen[u], 0), !filtrado && T.n_registradas ? `de ${T.n_registradas} con capacidad` : "plantas"],
      [`Térmicas fuera de mérito el ${dia}`, G.fmt(nFm[u], 0), `plantas, ${G.fmt(fm[u], 1)} GWh`],
      [`Generación térmica real el ${dia}`, G.fmt(real[u], 1), `GWh; ideal ${G.fmt(ideal[u], 1)}`],
      [`Promedio de ${n} días: térmicas con generación`, G.fmt(prom_(nGen), 0), `plantas; ${G.fmt(prom_(pctMerito), 1)}% en mérito`],
    ];
    $("cifras-termicas").innerHTML = cif.map(([t, v, sm]) => `<div><dt>${esc(t)}</dt><dd>${esc(v)}<small>${esc(sm)}</small></dd></div>`).join("");
    $("hallazgo-termicas").textContent = u < 0 ? "XM no publicó generación térmica por planta en la ventana." :
      `El ${dia} generaron ${G.fmt(nGen[u], 0)} plantas térmicas${sufF} (${G.fmt(nIdeal[u], 0)} en el despacho ideal); ${G.fmt(nFm[u], 0)} tuvieron generación fuera de mérito. ` +
      `La generación térmica real fue ${G.fmt(real[u], 1)} GWh y la ideal ${G.fmt(ideal[u], 1)} GWh.`;

    // tabla por planta
    const sumaN = (v) => { const a = cut(v).filter(hay); return a.length ? a.reduce((p, q2) => p + q2, 0) : null; };
    const filas = pl.map((p) => {
      const g = sumaN(p.gen), i = sumaN(p.ideal), f = sumaN(p.fm);
      return { c: p.c, n: p.n, ag: p.ag, comb: p.comb, dias: cut(p.gen).filter((v) => hay(v) && v > 0).length, gen: g, ideal: i,
               dif: hay(g) && hay(i) ? g - i : null, fm: f, pfm: hay(f) && g ? (f / g) * 100 : null, prog: sumaN(p.prog) };
    }).filter((f) => f.dias > 0 || (f.ideal || 0) > 0);
    $("cap-t-tabla").textContent = `Plantas térmicas en los últimos ${n} días (${filas.length} con generación real o ideal; GWh)`;
    G.tabla($("t-termicas"), [{ k: "n", t: "Planta" }, { k: "ag", t: "Agente" }, { k: "comb", t: "Combustible" },
      { k: "dias", t: "Días con generación", num: true, dec: 0 }, { k: "gen", t: "Real", num: true, dec: 1 }, { k: "ideal", t: "Ideal", num: true, dec: 1 },
      { k: "dif", t: "Real − ideal", num: true, dec: 1 }, { k: "fm", t: "Fuera de mérito", num: true, dec: 1 },
      { k: "pfm", t: "Fuera de mérito (% de la real)", num: true, dec: 1 }, { k: "prog", t: "Programada", num: true, dec: 1 }],
      filas, { orden: { k: "gen", desc: true }, vacio: "Ninguna planta térmica coincide con los filtros." });
  }

  // ---------------- SIMEM: SICEP, pronóstico del CND y banderas de pruebas
  const cifrasHTML = (cif) => cif.map(([t, v, sm]) => `<div><dt>${esc(t)}</dt><dd>${esc(v)}<small>${esc(sm || "")}</small></dd></div>`).join("");
  const promSimple = (v) => { const a = (v || []).filter(hay); return a.length ? a.reduce((p, q) => p + q, 0) / a.length : null; };
  const opciones = (sel, valores) => {
    if (sel.dataset.listo) return;
    [...new Set(valores)].filter(Boolean).sort().forEach((t) => { const o = document.createElement("option"); o.value = o.textContent = t; sel.appendChild(o); });
    sel.dataset.listo = "1";
  };

  function sicep() {
    const Sx = D.sicep, C = paleta();
    const ids = ["g-sicep-curva", "g-sicep-horario", "t-sicep-com"];
    if (!Sx || !Sx.x) { ids.forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización.")); return; }
    const n = Math.min(S.hsicep, Sx.x.length), c = (v) => (v || []).slice(0, n);
    const L = (nn, v, col, ex) => Object.assign({ n: nn, v, c: col, tipo: "linea" }, ex || {});
    const pm = D.precio.mensual, ib = pm.actual.length - 1;
    const reg = D.contratos_mercado.regulado, ir = reg.length - 1;
    $("cap-sicep-curva").textContent = `Precio de los contratos del SICEP para el mercado regulado por mes de entrega, publicación del ${Sx.publicacion} ($/kWh)`;
    G.dibujar($("g-sicep-curva"), { x: c(Sx.x), cero: false, dec: 1, suf: " $/kWh", series: [
      L("SICEP: precio promedio ponderado (PPP)", c(Sx.ppp), C.azul, { grosor: 2.4 }),
      L("SICEP: percentil 5", c(Sx.p5), C.celeste, { dash: "4 4", grosor: 1.3 }),
      L("SICEP: percentil 95", c(Sx.p95), C.celeste, { dash: "4 4", grosor: 1.3 }),
      L("Contratos entre agentes: PPP (SIMEM 178428)", c(Sx.bilateral_ppp), C.navy, { dash: "8 4", grosor: 1.6 }),
      L(`Precio de bolsa promedio de ${pm.x[ib]}`, c(Sx.x).map(() => pm.actual[ib]), C.rojo, { dash: "2 3", grosor: 1.2 }),
      L(`Contratos regulados, precio promedio de ${D.contratos_mercado.x[ir]}`, c(Sx.x).map(() => reg[ir]), C.ambar, { dash: "2 3", grosor: 1.2 })] });
    const p12 = promSimple(Sx.ppp.slice(0, 12)), b12 = promSimple((Sx.bilateral_ppp || []).slice(0, 12));
    $("cifras-sicep").innerHTML = cifrasHTML([
      [`SICEP, ${Sx.x[0]}`, G.fmt(Sx.ppp[0], 1), `$/kWh; ${Sx.contratos[0] ?? "–"} contratos`],
      ["SICEP, promedio de los 12 primeros meses", G.fmt(p12, 1), "$/kWh (promedio simple del PPP mensual)"],
      ["Contratos entre agentes, mismos meses", G.fmt(b12, 1), "$/kWh"],
      [`Precio de bolsa de ${pm.x[ib]}`, G.fmt(pm.actual[ib], 1), "$/kWh"]]);
    $("hallazgo-sicep").textContent = hay(p12) && hay(b12)
      ? `En la publicación del ${Sx.publicacion}, el precio promedio ponderado de los contratos del SICEP para los meses de ${Sx.x[0]} a ${Sx.x[Math.min(11, Sx.x.length - 1)]} promedia ${G.fmt(p12, 1)} $/kWh, ` +
        `${G.fmt(Math.abs(p12 - b12), 1)} $/kWh ${p12 >= b12 ? "por encima" : "por debajo"} del de los contratos entre agentes y ${G.fmt(Math.abs(p12 - pm.actual[ib]), 1)} $/kWh ${p12 >= pm.actual[ib] ? "por encima" : "por debajo"} del precio de bolsa de ${pm.x[ib]}.`
      : "";
    const h = Sx.horario;
    if (h) {
      $("cap-sicep-horario").textContent = `Precio por hora de los contratos del SICEP: ${h.mes} y promedio de los ${h.meses} meses publicados ($/kWh)`;
      G.dibujar($("g-sicep-horario"), { x: h.ppp.map((_, i) => String(i + 1)), rotuloX: "Hora", cero: false, dec: 1, suf: " $/kWh", series: [
        L(`PPP ${h.mes}`, h.ppp, C.azul, { grosor: 2.2 }), L(`Percentil 5, ${h.mes}`, h.p5, C.celeste, { dash: "4 4" }),
        L(`Percentil 95, ${h.mes}`, h.p95, C.celeste, { dash: "4 4" }), L(`PPP promedio de ${h.meses} meses`, h.ppp12, C.navy, { dash: "8 4", grosor: 1.6 })] });
    } else G.vacio($("g-sicep-horario"), "SIMEM no publicó precios horarios en la última publicación.");
    const com = Sx.comercializadores || [];
    opciones($("fs-vinc"), com.map((x) => x.vinc));
    const vinc = $("fs-vinc").value, q = $("fs-com").value.trim().toLowerCase();
    const tot12 = promSimple((Sx.meses12 || []).map((m) => Sx.ppp[Sx.x.indexOf(m)]).filter((v, i, arr) => v !== undefined));
    const filas = com.filter((x) => (!vinc || x.vinc === vinc) && (!q || x.n.toLowerCase().includes(q) || x.c.toLowerCase().includes(q))).map((x) => ({
      c: x.c, n: x.n, cod: x.c, vinc: x.vinc, p1: x.ppp[0], p12: promSimple(x.ppp), meses: x.ppp.filter(hay).length,
      min: Math.min(...x.ppp.filter(hay)), max: Math.max(...x.ppp.filter(hay)), ct: Math.max(0, ...x.contratos.filter(hay)) }));
    filas.forEach((f) => { if (!isFinite(f.min)) { f.min = null; f.max = null; } f.dif = hay(f.p12) && hay(tot12) ? f.p12 - tot12 : null; });
    $("cap-sicep-com").textContent = `Precios de los contratos del SICEP por comercializador, ${(Sx.meses12 || [])[0] || ""} a ${(Sx.meses12 || []).slice(-1)[0] || ""} (${filas.length} comercializadores; $/kWh)`;
    G.tabla($("t-sicep-com"), [{ k: "n", t: "Comercializador" }, { k: "cod", t: "Código SIC" }, { k: "vinc", t: "Vinculación" },
      { k: "p1", t: `PPP ${(Sx.meses12 || [])[0] || ""}`, num: true, dec: 1 }, { k: "p12", t: `PPP ${(Sx.meses12 || []).length} meses`, num: true, dec: 1 },
      { k: "dif", t: "Frente al total SICEP (mismos meses)", num: true, dec: 1 }, { k: "min", t: "Mínimo mensual", num: true, dec: 1 },
      { k: "max", t: "Máximo mensual", num: true, dec: 1 }, { k: "meses", t: "Meses con dato", num: true, dec: 0 }, { k: "ct", t: "Contratos (máx. mensual)", num: true, dec: 0 }],
      filas, { orden: { k: "p12", desc: true }, vacio: com.length ? "Ningún comercializador coincide con los filtros." : "SIMEM no publicó precios por comercializador." });
  }

  function cnd() {
    const K = D.cnd, C = paleta();
    const cC = document.querySelector('[data-corte="cnd"]');
    if (!K || !K.dias) {
      if (cC) cC.textContent = "";
      ["g-cnd-horas", "g-cnd-dias"].forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización."));
      return;
    }
    const mes = mesLargo(K.mes);
    if (cC) cC.textContent = `${mes}, publicado por SIMEM el ${diaLargo(K.publicacion)}. SIMEM publica el pronóstico una vez al mes, el día 1, para el mes anterior completo.`;
    const L = (nn, v, col, ex) => Object.assign({ n: nn, v, c: col, tipo: "linea" }, ex || {});
    const desv = hay(K.pron_total) && hay(K.real_total) ? ((K.pron_total - K.real_total) / K.real_total) * 100 : null;
    const sg = (v, d) => (v >= 0 ? "+" : "−") + G.fmt(Math.abs(v), d);
    $("cifras-cnd").innerHTML = cifrasHTML([
      [`Pronóstico del CND, ${mes.toLowerCase()}`, hay(K.pron_total) ? G.fmt(K.pron_total, 1) : "–", "GWh"],
      ["Demanda real del mes", hay(K.real_total) ? G.fmt(K.real_total, 1) : "–", hay(K.real_total) ? "GWh" : "XM aún no publica todas las horas"],
      ["Pronóstico − real", hay(desv) ? sg(desv, 2) : "–", "%"],
      ["Desviación absoluta media por hora", hay(K.mape_h) ? G.fmt(K.mape_h, 2) : "–", `% en ${G.fmt(K.horas_comparadas, 0)} horas`]]);
    $("hallazgo-cnd").textContent = hay(desv)
      ? `En ${mes.toLowerCase()} el CND pronosticó ${G.fmt(K.pron_total, 1)} GWh y la demanda real fue ${G.fmt(K.real_total, 1)} GWh (${sg(desv, 2)}%). ` +
        `Hora a hora, el pronóstico se desvió en promedio ${G.fmt(K.mape_h, 2)}% (sesgo ${sg(K.sesgo_h, 2)}%). Demanda real: ${K.fuente_real || "XM"}.`
      : `SIMEM publicó el pronóstico de ${mes.toLowerCase()}; XM aún no publica la demanda real de todas sus horas.`;
    const horas = Array.from({ length: 24 }, (_, h) => `${h + 1}`);
    G.dibujar($("g-cnd-horas"), { x: horas, rotuloX: "Periodo", dec: 0, suf: " MWh", cero: false, series: [
      L("Pronóstico del CND, promedio del mes", K.perfil_pron, C.navy, { dash: "6 3", grosor: 1.8 }), L("Demanda real, promedio del mes", K.perfil_real, C.azul, { grosor: 2 })] });
    const dv = K.dias.map((_, i) => (hay(K.pron_d[i]) && hay(K.real_d[i]) && K.real_d[i] ? ((K.pron_d[i] - K.real_d[i]) / K.real_d[i]) * 100 : null));
    G.dibujar($("g-cnd-dias"), { x: K.dias, fechas: true, cero: false, dec: 1, suf: " GWh", dec2: 2, suf2: "%", series: [
      L("Pronóstico del CND", K.pron_d, C.navy, { dash: "6 3", grosor: 1.6 }), L("Demanda real", K.real_d, C.azul, { grosor: 2 }),
      { n: "Desviación del pronóstico (eje derecho)", v: dv, c: C.rojo, tipo: "barra", eje: 2 }] });
  }

  // ---------------- comparativos del último día: por fecha o por el mismo día de la semana
  const diaCorto = (iso) => new Date(iso + "T12:00").toLocaleDateString("es-CO", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  function comparativo(id, filas) {
    const cont = $("t-" + id);
    if (!filas || !filas.length) { G.vacio(cont, "Este dato aparecerá con la próxima actualización."); return null; }
    const modo = S.comparar, REF = [["d1", modo === "fecha" ? "Día anterior" : "Una semana antes"], ["m1", "Mes anterior"], ["a1", "Año anterior"]];
    const vari = (f, ref) => {
      if (!hay(f.d.v) || !ref || !hay(ref.v)) return null;
      return f.tipo === "pp" ? f.d.v - ref.v : (ref.v ? ((f.d.v / ref.v) - 1) * 100 : null);
    };
    const txtVar = (f, v) => (hay(v) ? (v > 0 ? "+" : v < 0 ? "−" : "") + G.fmt(Math.abs(v), 1) + (f.tipo === "pp" ? " p.p." : "%") : "");
    let h = `<table><thead><tr><th scope="col">Variable</th><th scope="col" class="num">Último día</th>` +
      REF.map(([, t]) => `<th scope="col" class="num">${t}</th>`).join("") + "</tr></thead><tbody>";
    const csvF = [];
    filas.forEach((f) => {
      const refs = f[modo];
      h += `<tr><th scope="row">${esc(f.n)} <small>(${esc(f.u)})</small></th><td class="num"><span class="valor-dia">${G.fmt(f.d.v, f.dec)}</span><span class="variacion">${diaCorto(f.d.f)}</span></td>`;
      const fila = { n: `${f.n} (${f.u})`, fecha: f.d.f, v: f.d.v };
      REF.forEach(([k]) => {
        const r = refs[k], v = vari(f, r);
        const cls = hay(v) ? (v > 0 ? " variacion--sube" : v < 0 ? " variacion--baja" : "") : "";
        h += hay(r.v)
          ? `<td class="num">${G.fmt(r.v, f.dec)}<span class="variacion${cls}">${[txtVar(f, v), diaCorto(r.f)].filter(Boolean).join(", ")}</span></td>`
          : `<td class="num"><span class="variacion">sin dato del ${diaCorto(r.f)}</span></td>`;
        fila[`f_${k}`] = r.f; fila[`v_${k}`] = r.v; fila[`var_${k}`] = hay(v) ? Math.round(v * 10) / 10 : null;
      });
      h += "</tr>"; csvF.push(fila);
    });
    cont.innerHTML = h + "</tbody></table>";
    cont._o = null; cont._items = null;
    cont._tabla = { cols: [{ k: "n", t: "Variable" }, { k: "fecha", t: "Último día" }, { k: "v", t: "Valor", num: true },
      ...REF.flatMap(([k, t]) => [{ k: `f_${k}`, t: `${t}: fecha` }, { k: `v_${k}`, t: `${t}: valor`, num: true }, { k: `var_${k}`, t: `${t}: variación`, num: true }])], filas: csvF };
    $("fuente-" + id).textContent = "Fuente: XM Sinergox: " + [...new Set(filas.map((f) => f.fuente))].join(", ") +
      `. Cada fila usa el último día que XM publicó para esa variable. ${modo === "fecha" ? "Referencias: el día anterior y la misma fecha del mes y del año anteriores." : "Referencias: 7, 28 y 364 días antes, el mismo día de la semana."} Variación en % salvo en las variables que ya son porcentajes (puntos porcentuales). Sin dato: XM no publicó ese día; no se estima.`;
    return { filas, vari, txtVar };
  }
  function comparativos() {
    document.querySelectorAll("[data-comparar]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.comparar === S.comparar)));
    const c = D.comparativo || {};
    const op = comparativo("comparativo-op", c.operativa), co = comparativo("comparativo-com", c.comercial);
    const busca = (r, k) => r && r.filas.find((f) => f.k === k);
    const contra = { d1: S.comparar === "fecha" ? "al día anterior" : "a una semana antes", m1: "al mes anterior", a1: "al año anterior" };
    // "subió 3,2% frente al día anterior y 8,1% frente al año anterior"; sin cambio cuando la variación redondeada es cero
    const cambio = (r, f, refs) => {
      const p = refs.map((k) => [k, r.vari(f, f[S.comparar][k])]).filter(([, v]) => hay(v));
      if (!p.length) return null;
      const items = p.map(([k, v], i) => {
        const verbo = Math.abs(v) < 0.05 ? "no cambió" : v > 0 ? "subió" : "bajó";
        const mismo = i && verbo === (Math.abs(p[i - 1][1]) < 0.05 ? "no cambió" : p[i - 1][1] > 0 ? "subió" : "bajó");
        const cifra = verbo === "no cambió" ? "" : `${r.txtVar(f, Math.abs(v)).replace("+", "")} `;
        return `${mismo ? "" : verbo + " "}${cifra}frente ${contra[k]}`;
      });
      return items.length > 1 ? items.slice(0, -1).join(", ") + " y " + items[items.length - 1] : items[0];
    };
    const fd = busca(op, "demanda"), fe = busca(op, "embalse"), fp = busca(co, "precio");
    const partesOp = [];
    if (fd) { const c1 = cambio(op, fd, ["d1", "a1"]); if (c1) partesOp.push(`la demanda del SIN ${c1}`); }
    if (fe && hay(fe.d.v)) { const va = op.vari(fe, fe[S.comparar].a1); partesOp.push(`los embalses quedaron en ${G.fmt(fe.d.v, 1)}%` + (hay(va) ? `, ${op.txtVar(fe, va)} frente al año anterior` : "")); }
    $("hallazgo-comparativo-op").textContent = fd && partesOp.length ? `${diaLargo(fd.d.f)}: ${partesOp.join("; ")}.` : "";
    const c2 = fp ? cambio(co, fp, ["d1", "m1", "a1"]) : null;
    $("hallazgo-comparativo-com").textContent = fp ? `${diaLargo(fp.d.f)}: el precio de bolsa promedió ${G.fmt(fp.d.v, 1)} $/kWh` + (c2 ? ` y ${c2}` : "") + "." : "";
  }

  // ---------------- despacho, intercambios y demanda no atendida (SIMEM)
  function operacion() {
    const O = D.operacion || {}, C = paleta(), L = (n, v, c, ex) => Object.assign({ n, v, c, tipo: "linea" }, ex || {});
    const B = (n, v, c, ex) => Object.assign({ n, v, c, tipo: "barra" }, ex || {});
    const cm = O.costo_marginal, it = O.intercambios, dn = O.dna;
    if (cm && cm.x) {
      const k = cm.x.length - S.ventana < 0 ? 0 : cm.x.length - S.ventana;
      G.dibujar($("g-o-cmg"), { x: cm.x.slice(k), fechas: true, dec: 1, suf: " $/kWh", cero: false, series: [
        L("Costo marginal del despacho", cm.despacho.slice(k), C.azul, { grosor: 2 }), L("Costo marginal del redespacho", cm.redespacho.slice(k), C.navy, { dash: "6 3", grosor: 1.6 })] });
    } else G.vacio($("g-o-cmg"), "Este dato aparecerá con la próxima actualización.");
    if (it && it.x) G.dibujar($("g-o-inter"), { x: ventana(it.x), fechas: true, dec: 2, suf: " GWh", series: [
      B("Exportaciones a Ecuador", ventana(it.expo), C.azul), B("Importaciones desde Ecuador", ventana(it.impo), C.ambar)] });
    else G.vacio($("g-o-inter"), "Este dato aparecerá con la próxima actualización.");
    if (dn && dn.x) {
      const col = { "No Programada": C.rojo, "Programada": C.ambar };
      G.dibujar($("g-o-dna"), { x: ventana(dn.x), fechas: true, apiladas: true, dec: 1, suf: " MWh", series:
        Object.entries(dn.origen).map(([o, v]) => B(`Demanda no atendida ${o.toLowerCase()}`, ventana(v), col[o] || C.gris)) });
      G.tabla($("t-dna"), [{ k: "inicio", t: "Inicio" }, { k: "fin", t: "Fin" }, { k: "subarea", t: "Subárea" }, { k: "origen", t: "Origen" },
        { k: "mwh", t: "Energía no atendida (MWh)", num: true, dec: 1 }, { k: "descripcion", t: "Descripción" }], dn.eventos_ultimo || [], { orden: { k: "mwh", desc: true }, vacio: "Sin eventos publicados." });
      $("cap-t-dna").textContent = `Eventos de demanda no atendida del ${diaLargo(dn.ultimo)}`;
    } else { G.vacio($("g-o-dna"), "Este dato aparecerá con la próxima actualización."); G.vacio($("t-dna")); }
    const partes = [];
    if (cm && cm.ultimo_despacho) { const hv = (cm.horas_ultimo || []).filter(hay); if (hv.length) partes.push(`El despacho económico del ${diaLargo(cm.ultimo_despacho)} tiene un costo marginal promedio de ${G.fmt(hv.reduce((a, b) => a + b, 0) / hv.length, 1)} $/kWh, entre ${G.fmt(Math.min(...hv), 1)} y ${G.fmt(Math.max(...hv), 1)} según la hora`); }
    if (it && it.ultimo) { const i = it.x.indexOf(it.ultimo); partes.push(`el ${diaLargo(it.ultimo)} se exportaron ${G.fmt(it.expo[i] || 0, 2)} GWh a Ecuador y se importaron ${G.fmt(it.impo[i] || 0, 2)} GWh`); }
    if (dn && dn.ultimo) { const tot = (dn.eventos_ultimo || []).reduce((a, e) => a + (e.mwh || 0), 0); partes.push(`el último día con eventos de demanda no atendida fue el ${diaLargo(dn.ultimo)}, con ${G.fmt(tot, 1)} MWh en sus ${dn.eventos_ultimo.length} eventos de mayor energía`); }
    $("hallazgo-operacion").textContent = partes.length ? partes.join("; ").replace(/^./, (c) => c.toUpperCase()) + "." : "";
  }

  // ---------------- proyecciones del CND: corto plazo (próxima semana) y mediano plazo (104 semanas)
  const nombreCaso = (c) => String(c).replace(/^_/, "").replace(/_/g, " ");
  function cortoPlazo() {
    const P = (D.proyecciones || {}).corto || {}, C = paleta(), L = (n, v, c, ex) => Object.assign({ n, v, c, tipo: "linea" }, ex || {});
    const E = P.embalse, B = P.balance, cC = document.querySelector('[data-corte="corto"]');
    if (!E && !B) { ["g-cp-embalse", "g-cp-balance"].forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización.")); if (cC) cC.textContent = ""; return; }
    const ej = (E && E.ejecucion) || (B && B.ejecucion);
    const fin = (E || B).x[(E || B).x.length - 1];
    if (cC) cC.textContent = `Corrida del ${diaLargo(ej)}, con horizonte al ${diaLargo(fin)}. El CND la publica cada semana.`;
    const cols = [C.azul, C.navy, C.celeste, C.ambar, C.gris];
    if (E) G.dibujar($("g-cp-embalse"), { x: E.x, fechas: true, dec: 1, suf: "%", cero: false, series: Object.entries(E.casos).map(([c, v], i) => L(nombreCaso(c), v, cols[i % cols.length], { grosor: 2 })) });
    else G.vacio($("g-cp-embalse"));
    const sc = $("fc-caso");
    if (B && !sc.dataset.listo) { const cs = Object.keys(B.casos); sc.innerHTML = cs.map((c) => `<option value="${esc(c)}">${esc(nombreCaso(c))}</option>`).join(""); sc.value = cs[Math.floor(cs.length / 2)] || cs[0]; sc.dataset.listo = "1"; }
    const caso = B && B.casos[sc.value];
    if (caso) {
      const TEC = { Hidraulica: ["Hidráulica", C.azul], Termica: ["Térmica", C.navy], Solar: ["Solar", C.verde], Eolica: ["Eólica", C.celeste] };
      G.dibujar($("g-cp-balance"), { x: B.x, fechas: true, apiladas: true, dec: 1, suf: " GWh", series: [
        ...Object.entries(caso.generacion).map(([t, v]) => ({ n: (TEC[t] || [t])[0], v, c: (TEC[t] || [0, C.gris])[1], tipo: "barra" })),
        L("Demanda", caso.demanda, C.rojo, { grosor: 2 }),
        ...(caso.deficit.some((v) => v > 0) ? [L("Déficit", caso.deficit, C.ambar, { dash: "4 3" })] : [])] });
    } else G.vacio($("g-cp-balance"));
    const partes = [];
    if (E) { const ult = Object.entries(E.casos).map(([c, v]) => [c, [...v].reverse().find(hay)]).filter(([, v]) => hay(v));
      if (ult.length) partes.push(`Al ${diaLargo(E.x[E.x.length - 1])} el CND proyecta los embalses del SIN entre ${G.fmt(Math.min(...ult.map((u) => u[1])), 1)}% y ${G.fmt(Math.max(...ult.map((u) => u[1])), 1)}% según el escenario`); }
    if (B) { const def = Object.values(B.casos).flatMap((c) => c.deficit).filter(hay); partes.push(def.some((v) => v > 0) ? `algún escenario proyecta déficit, con un máximo de ${G.fmt(Math.max(...def), 3)} GWh en un día` : "ningún escenario proyecta déficit en la semana"); }
    $("hallazgo-corto").textContent = partes.length ? partes.join("; ") + "." : "";
  }
  function medianoPlazo() {
    const P = (D.proyecciones || {}).mediano || {}, C = paleta(), cC = document.querySelector('[data-corte="mediano"]');
    const L = (n, v, c, ex) => Object.assign({ n, v, c, tipo: "linea" }, ex || {});
    const pub = (P.reservas || P.costo_marginal || P.demanda || {}).publicacion;
    if (cC) cC.textContent = pub ? `Publicación del ${diaLargo(pub)}. SIMEM actualiza el estudio cada semana.` : "";
    const serie = (o, id, suf, dec) => {
      if (!o) { G.vacio($(id), "Este dato aparecerá con la próxima actualización."); return; }
      const cs = o.casos, det = Object.keys(cs).filter((c) => !/^Percentil|^Promedio/.test(c));
      G.dibujar($(id), { x: o.x, fechas: true, dec, suf, cero: false, series: [
        ...(cs["Percentil 95"] ? [L("Percentil 95", cs["Percentil 95"], C.claro, { dash: "4 3" })] : []),
        ...(cs["Promedio"] ? [L("Promedio estocástico", cs["Promedio"], C.azul, { grosor: 2.4 })] : []),
        ...(cs["Percentil 5"] ? [L("Percentil 5", cs["Percentil 5"], C.claro, { dash: "4 3" })] : []),
        ...det.map((c, i) => L(`Caso ${nombreCaso(c)}`, cs[c], [C.navy, C.ambar, C.verde, C.gris][i % 4], { grosor: 1.3 }))] });
    };
    serie(P.reservas, "g-mp-reservas", "%", 1);
    serie(P.costo_marginal, "g-mp-cmg", " USD/kWh", 3);
    if (P.demanda) {
      const dm = Object.values(P.demanda.casos)[0], df = P.deficit;
      const maxDef = df ? df.x.map((_, i) => Math.max(0, ...Object.values(df.casos).map((v) => v[i] || 0))) : null;
      G.dibujar($("g-mp-demanda"), { x: P.demanda.x, fechas: true, dec: 1, suf: " GWh", dec2: 3, suf2: " GWh", cero: false, series: [
        L("Demanda del SIN", dm, C.azul, { grosor: 2 }), ...(maxDef ? [{ n: "Déficit, máximo entre casos (eje derecho)", v: maxDef, c: C.rojo, tipo: "barra", eje: 2 }] : [])] });
    } else G.vacio($("g-mp-demanda"), "Este dato aparecerá con la próxima actualización.");
    const partes = [];
    if (P.deficit) {
      // déficit: caso y semana del máximo, y qué casos no proyectan déficit
      const max = {}; Object.entries(P.deficit.casos).forEach(([c, v]) => { v.forEach((x, i) => { if (hay(x) && x > 0 && (!max[c] || x > max[c].v)) max[c] = { v: x, f: P.deficit.x[i] }; }); });
      const con = Object.entries(max).sort((a, b) => b[1].v - a[1].v), sin = Object.keys(P.deficit.casos).filter((c) => !max[c]);
      const nom = (c) => (/^Percentil|^Promedio/.test(c) ? `el ${c.toLowerCase()} del análisis estocástico` : `el caso ${nombreCaso(c)}`);
      if (!con.length) partes.push("ningún caso proyecta déficit en el horizonte");
      else {
        const [c0, m0] = con[0], dm = P.demanda ? Object.values(P.demanda.casos)[0][P.demanda.x.indexOf(m0.f)] : null;
        partes.push(`${nom(c0)} proyecta déficit de hasta ${G.fmt(m0.v, 3)} GWh por día la semana del ${diaLargo(m0.f)}` + (hay(dm) && dm ? ` (${G.fmt(m0.v / dm * 100, 1)}% de la demanda proyectada esa semana)` : "") +
          con.slice(1).map(([c, m]) => `; ${nom(c)}, hasta ${G.fmt(m.v, 3)} GWh`).join("") +
          (sin.some((c) => !/^Percentil|^Promedio/.test(c)) ? "; ningún caso determinístico proyecta déficit" : ""));
      }
    }
    if (P.reservas && P.reservas.casos["Promedio"]) { const v = P.reservas.casos["Promedio"], p5 = P.reservas.casos["Percentil 5"] || [];
      const i = v.reduce((k, x, j) => (hay(x) && (k < 0 || x < v[k]) ? j : k), -1);
      if (i >= 0) partes.push(`en el promedio estocástico las reservas bajan hasta ${G.fmt(v[i], 1)}% la semana del ${diaLargo(P.reservas.x[i])}` + (hay(p5[i]) ? ` (${G.fmt(p5[i], 1)}% en el percentil 5)` : "")); }
    if (P.costo_marginal && P.costo_marginal.casos["Promedio"]) { const v = P.costo_marginal.casos["Promedio"].filter(hay); if (v.length) partes.push(`el costo marginal promedio proyectado va de ${G.fmt(Math.min(...v), 3)} a ${G.fmt(Math.max(...v), 3)} USD/kWh`); }
    $("hallazgo-mediano").textContent = partes.length ? partes.join("; ").replace(/^./, (c) => c.toUpperCase()) + "." : "";
  }

  // ---------------- compras y ventas en bolsa por agente, con filtros de negocio y empresa
  function bolsaAgentes() {
    const sp = $("fb-periodo"), bd = D.bolsa_dia || {};
    if (!sp.dataset.listo) {
      const ops = [];
      if (bd.x && bd.x.length) { ops.push(["dia", `Último día publicado (${diaCorto(bd.x[bd.x.length - 1])})`]); ops.push(["7d", `Últimos 7 días publicados`]); }
      ops.push(["mes", `Mes cerrado (${D.meta.mes})`]);
      sp.innerHTML = ops.map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join(""); sp.dataset.listo = "1";
    }
    const per = sp.value, neg = $("fb-negocio").value, nivel = $("fb-nivel").value, top = +$("fb-top").value;
    let base;
    if (per === "mes") {
      const i = D.bolsa.x.length - 1;
      base = (D.agentes || []).map((a) => ({ c: a.c, n: a.n, g: a.g, a: a.a, cb: (a.cb || [])[i] || 0, vb: (a.vb || [])[i] || 0 }));
    } else {
      const n = per === "dia" ? 1 : 7;
      base = (bd.agentes || []).map((a) => ({ c: a.c, n: a.n, g: a.g, a: a.a, cb: a.cb.slice(-n).reduce((p, q) => p + (q || 0), 0), vb: a.vb.slice(-n).reduce((p, q) => p + (q || 0), 0) }));
    }
    base = base.filter((a) => (a.cb || a.vb) && (!neg || a.a === neg));
    const se = $("fb-empresa"), elegida = se.value;
    const empresas = [...new Set(base.map((a) => a.g))].sort((x, y) => x.localeCompare(y, "es"));
    se.innerHTML = `<option value="">Todas</option>` + empresas.map((g) => `<option${g === elegida ? " selected" : ""}>${esc(g)}</option>`).join("");
    let filas = base.filter((a) => !se.value || a.g === se.value);
    const tc = filas.reduce((p, a) => p + a.cb, 0), tv = filas.reduce((p, a) => p + a.vb, 0);
    if (nivel === "g") {
      const g = {};
      filas.forEach((a) => { (g[a.g] ||= { c: `${a.c.slice(0, 3)}`, n: a.g, a: "", g: a.g, cb: 0, vb: 0, k: 0 }); g[a.g].cb += a.cb; g[a.g].vb += a.vb; g[a.g].k++; });
      filas = Object.values(g).map((x) => ({ ...x, a: `${x.k} ${x.k === 1 ? "código" : "códigos"}` }));
    }
    filas.sort((x, y) => (y.cb + y.vb) - (x.cb + x.vb));
    const vis = top ? filas.slice(0, top) : filas;
    const mx = Math.max(1e-9, ...vis.map((a) => Math.max(a.cb, a.vb)));
    const dec = per === "mes" ? 1 : 2;
    const cont = $("g-bolsa-agentes");
    cont._o = null; cont._tabla = { cols: [{ k: "n", t: nivel === "g" ? "Empresa" : "Agente" }, { k: "c", t: "Código SIC" }, { k: "a", t: nivel === "g" ? "Códigos" : "Negocio" },
      { k: "cb", t: "Compras en bolsa (GWh)", num: true }, { k: "vb", t: "Ventas en bolsa (GWh)", num: true }, { k: "neto", t: "Neto (GWh)", num: true }],
      filas: vis.map((a) => ({ ...a, neto: a.vb - a.cb })) };
    cont.innerHTML = vis.length ? `<div class="espejo__cabeza"><span>${nivel === "g" ? "Empresa" : "Agente"}</span><span>Compras en bolsa (GWh)</span><span>Ventas en bolsa (GWh)</span></div>` +
      vis.map((a) => `<div class="espejo__fila"><div class="espejo__nombre">${esc(a.n)}<small>${esc(nivel === "g" ? a.a : `${a.c}, ${a.a}`)}</small></div>` +
        `<div class="espejo__lado espejo__lado--compra">${a.cb ? G.fmt(a.cb, dec) : ""}<div class="espejo__barra espejo__barra--compra" style="width:${(a.cb / mx * 85).toFixed(1)}%" ${a.cb ? "" : "hidden"}></div></div>` +
        `<div class="espejo__lado espejo__lado--venta"><div class="espejo__barra espejo__barra--venta" style="width:${(a.vb / mx * 85).toFixed(1)}%" ${a.vb ? "" : "hidden"}></div>${a.vb ? G.fmt(a.vb, dec) : ""}</div></div>`).join("")
      : `<p class="vacio">Ningún agente coincide con los filtros.</p>`;
    const perTxt = per === "mes" ? `en ${D.meta.mes}` : per === "dia" ? `el ${diaLargo(bd.x[bd.x.length - 1])}` : `entre el ${diaLargo(bd.x[Math.max(0, bd.x.length - 7)])} y el ${diaLargo(bd.x[bd.x.length - 1])}`;
    $("cap-bolsa-agentes").textContent = `Compras y ventas en bolsa ${perTxt} por ${nivel === "g" ? "empresa" : "agente"} (GWh)` + (top && filas.length > top ? `; ${top} de ${filas.length} de mayor volumen` : "");
    $("cifras-bolsa-agentes").innerHTML = cifrasHTML([
      ["Compras en bolsa", G.fmt(tc, dec), "GWh"], ["Ventas en bolsa", G.fmt(tv, dec), "GWh"],
      ["Neto (ventas − compras)", (tv - tc >= 0 ? "+" : "−") + G.fmt(Math.abs(tv - tc), dec), "GWh"], [nivel === "g" ? "Empresas" : "Agentes con transacciones", G.fmt(filas.length, 0), ""]]);
    const comp = [...filas].sort((x, y) => y.cb - x.cb)[0], vend = [...filas].sort((x, y) => y.vb - x.vb)[0];
    $("hallazgo-bolsa-agentes").textContent = comp && vend
      ? `${perTxt[0].toUpperCase() + perTxt.slice(1)}, el mayor comprador en bolsa fue ${comp.n} con ${G.fmt(comp.cb, dec)} GWh y el mayor vendedor ${vend.n} con ${G.fmt(vend.vb, dec)} GWh` +
        (neg || se.value ? "" : `; los comercializadores compraron ${G.fmt(base.filter((a) => a.a === "Comercialización").reduce((p, a) => p + a.cb, 0), dec)} GWh y los generadores vendieron ${G.fmt(base.filter((a) => a.a === "Generación").reduce((p, a) => p + a.vb, 0), dec)} GWh`) + "."
      : "No hay datos para la selección.";
  }

  function pruebas() {
    const P = D.pruebas, C = paleta();
    const cP = document.querySelector('[data-corte="pruebas"]');
    if (cP && P && P.x) cP.textContent = `Ventana fija de ${P.x.length} días para las pruebas del agente; banderas del CND del último año.`;
    if (!P || !P.x) { ["g-pruebas-dia", "t-pruebas"].forEach((id) => G.vacio($(id), "Este dato aparecerá con la próxima actualización.")); return; }
    const pl = P.plantas || [];
    opciones($("fp-tec"), pl.map((p) => p.tec));
    const tec = $("fp-tec").value, q = $("fp-buscar").value.trim().toLowerCase();
    let u = P.n_plantas.length - 1; while (u >= 0 && !hay(P.n_plantas[u])) u--;
    const dia = u >= 0 ? new Date(P.x[u] + "T12:00").toLocaleDateString("es-CO", { day: "numeric", month: "long" }) : "";
    const conPrueba = pl.filter((p) => p.horas > 0);
    const estados = Object.entries(P.cnd_estados || {}).map(([k, v]) => `${k}: ${G.fmt(v, 0)} h`).join("; ");
    $("cifras-pruebas").innerHTML = cifrasHTML([
      [`Plantas con prueba programada el ${dia}`, u >= 0 ? G.fmt(P.n_plantas[u], 0) : "–", `${G.fmt(P.horas[u], 0)} horas`],
      [`Plantas con prueba programada en ${P.x.length} días`, G.fmt(conPrueba.length, 0), `${G.fmt(conPrueba.reduce((a, p) => a + p.horas, 0), 0)} horas`],
      ["Último registro de prueba programada por el CND", P.cnd_ultima || "–", P.cnd_ultima ? "" : `sin registros desde ${P.cnd_desde || ""}`]]);
    $("hallazgo-pruebas").textContent = u >= 0
      ? `El ${dia} ${P.n_plantas[u] === 1 ? "una planta tenía" : `${P.n_plantas[u]} plantas tenían`} prueba de disponibilidad programada por el agente.` +
        (estados ? ` En el último año, las horas con bandera del CND fueron: ${estados}.` : " En el último año SIMEM no publica horas con prueba programada por el CND distintas de “sin evento”.")
      : "";
    $("cap-pruebas-dia").textContent = `Plantas con prueba de disponibilidad programada por día, últimos ${P.x.length} días`;
    G.dibujar($("g-pruebas-dia"), { x: P.x, fechas: true, dec: 0, suf: " plantas", dec2: 0, suf2: " h", series: [
      { n: "Plantas con prueba programada", v: P.n_plantas, c: C.azul, tipo: "barra" },
      { n: "Horas con prueba (eje derecho)", v: P.horas, c: C.navy, tipo: "linea", eje: 2, grosor: 1.4 }] });
    const filas = pl.filter((p) => (!tec || p.tec === tec) && coincide(p, q)).map((p) => ({ c: p.c, n: p.n, ag: p.ag, tec: p.tec, horas: p.horas, dias: p.dias,
      ultima: p.ultima || "", cnd: Object.entries(p.cnd || {}).map(([k, v]) => `${k} (${v} h)`).join(", "), hc: Object.values(p.cnd || {}).reduce((a, b) => a + b, 0) }));
    $("cap-pruebas").textContent = `Plantas con banderas de pruebas (${filas.length})`;
    G.tabla($("t-pruebas"), [{ k: "n", t: "Planta" }, { k: "ag", t: "Agente" }, { k: "tec", t: "Tecnología" },
      { k: "dias", t: `Días con prueba del agente (${P.x.length} días)`, num: true, dec: 0 }, { k: "horas", t: "Horas con prueba del agente", num: true, dec: 0 },
      { k: "ultima", t: "Última hora con prueba del agente" }, { k: "hc", t: "Horas con bandera del CND (último año)", num: true, dec: 0 }, { k: "cnd", t: "Estados de la bandera del CND" }],
      filas, { orden: { k: "horas", desc: true }, vacio: pl.length ? "Ninguna planta coincide con los filtros." : "SIMEM no publicó pruebas en la ventana." });
  }

  // ---------------- gráficos
  function graficos() {
    const C = paleta();
    const L = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "linea" }, extra || {});
    const B = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "barra" }, extra || {});
    const A = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "area", relleno: C.area, opacidad: 0.9, min: 0 }, extra || {});
    const M = (o) => ultimos(o);

    // portada: embalses y precio de bolsa en el mismo eje de tiempo
    const emTodo = corteDiario(D.embalses, ["actual", "anterior"]);
    const em = conCierre(D.embalses, ["actual", "anterior"]);
    const pd = conCierre(D.precio.diario, ["bolsa", "max_h"]);
    const pDia = Object.fromEntries(D.precio.diario.x.map((f, i) => [f, D.precio.diario.bolsa[i]]));
    let iCierre = -1; emTodo.x.forEach((f, i) => { if (f <= finMes()) iCierre = i; });
    $("cap-hidro-precio").textContent = `Nivel de los embalses del SIN y precio de bolsa diario, hasta el ${D.meta.corte_diario}; la línea marca el cierre de ${D.meta.mes}`;
    G.dibujar($("g-hidro-precio"), { x: emTodo.x, fechas: true, marca: iCierre < emTodo.x.length - 1 ? iCierre : undefined, dec: 1, suf: "%", sufEje1: "%", dec2: 0, suf2: " $/kWh", sufEje2: "", series: [
      A("Volumen útil de los embalses (%)", emTodo.actual, C.celeste, { grosor: 2 }),
      L("Precio de bolsa ($/kWh, eje derecho)", emTodo.x.map((f) => pDia[f] ?? null), C.navy, { eje: 2, grosor: 2 })] });

    const escasez = D.escasez || { nombres: {}, diario: {} };
    const escD = corteDiario(Object.assign({ x: D.precio.diario.x }, escasez.diario), Object.keys(escasez.nombres));
    const cv = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    G.dibujar($("g-precio-diario"), { x: pd.x, fechas: true, marca: pd.marca, cero: false, dec: 1, suf: " $/kWh", series: [
      L("Precio de bolsa", pd.bolsa, C.azul, { grosor: 2.2 }), L("Máximo horario", pd.max_h, C.claro, { grosor: 1 }),
      ...Object.entries(escasez.nombres).map(([m, n]) => L(n, escD[m], cv(ESC_COLOR[m] || "--gris-suave"), { dash: ESC_DASH[m] || true, grosor: 1.5 }))] });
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

    G.dibujar($("g-embalse"), { x: em.x, fechas: true, marca: em.marca, dec: 1, suf: "%", series: [
      A("Volumen útil", em.actual, C.azul, { grosor: 2 }), L("Un año antes", em.anterior, C.navy, { dash: true, grosor: 1.3 })] });
    G.horizontal($("g-embalse-agentes"), D.embalses.agentes.map((a) => ({ nombre: a.agente, valor: a.pct, color: C.celeste,
      texto: `${G.fmt(a.pct, 1)}% de ${G.fmt(a.capacidad, 0)} GWh` })), { max: 100, dec: 1, suf: "%" });
    const ap = D.aportes;
    G.dibujar($("g-aportes"), { x: M(ap.x), dec: 0, suf: " GWh", dec2: 0, suf2: "%", series: [
      B("Aportes", M(ap.aportes), C.azul), B("Media histórica", M(ap.media), C.claro), L("% de la media (eje derecho)", M(ap.pct), C.navy, { eje: 2 })] });

    const dr = D.demanda_real;
    if (dr) {
      if (S.vistadem === "diaria") {
        const dd = conCierre({ x: dr.diario.x, v: dr.diario.v }, ["v"]);
        G.dibujar($("g-demanda-real"), { x: dd.x, fechas: true, marca: dd.marca, cero: false, dec: 1, suf: " GWh", series: [L("Demanda real diaria", dd.v, C.azul, { grosor: 1.8 })] });
      } else {
        G.dibujar($("g-demanda-real"), { x: M(dr.x), apiladas: true, dec: 0, suf: " GWh", series: [
          B("Mercado regulado", M(dr.regulada), C.azul), B("Mercado no regulado", M(dr.no_regulada), C.celeste),
          L("Total del año anterior", M(dr.anterior), C.navy, { dash: true, grosor: 1.5 })] });
      }
    } else G.vacio($("g-demanda-real"), "Este dato aparecerá con la próxima actualización.");
    const dm = D.demanda;
    G.dibujar($("g-demanda"), { x: M(dm.x), dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Este periodo", M(dm.actual), C.azul), B("Año anterior", M(dm.anterior), C.claro), L("Variación anual (eje derecho)", M(dm.var), C.navy, { eje: 2 })] });
    upme();

    // generación real vs ideal y generación de seguridad
    const sg = D.seguridad;
    if (sg) {
      G.dibujar($("g-seguridad"), { x: M(sg.x), dec: 1, suf: " GWh", dec2: 2, suf2: "%", series: [
        B("Generación de seguridad", M(sg.seguridad), C.azul),
        L("Generación de seguridad (% de la generación real, eje derecho)", M(sg.pct), C.navy, { eje: 2, grosor: 2 })] });
    } else G.vacio($("g-seguridad"), "Este dato aparecerá con la próxima actualización.");
    tablaSeguridad();
    const tr = D.tecnologias;
    if (tr && tr.ideal) {
      const filas = [];
      [...new Set([...Object.keys(tr.series), ...Object.keys(tr.ideal)])].forEach((t) => {
        const re = suma(tr.series[t] || []), id = suma(tr.ideal[t] || []);
        filas.push({ nombre: `${t}, real`, valor: re, color: C.azul, texto: `${G.fmt(re, 0)} GWh` });
        filas.push({ nombre: `${t}, ideal`, valor: id, color: C.claro, texto: `${G.fmt(id, 0)} GWh (${re >= id ? "+" : "−"}${G.fmt(Math.abs(re - id), 0)})` });
      });
      $("cap-ideal-tec").textContent = `Generación real frente a ideal por tecnología en los últimos ${S.periodo} meses (GWh; entre paréntesis, real menos ideal)`;
      G.horizontal($("g-ideal-tec"), filas);
    } else G.vacio($("g-ideal-tec"), "Este dato aparecerá con la próxima actualización.");

    // generación real por tecnología o por fuente, en GWh o en % del mes
    const grupoSeries = S.agrupa === "tec" && D.tecnologias ? D.tecnologias.series : D.generacion.fuentes;
    const colorDe = (k) => (S.agrupa === "tec" && D.tecnologias ? cv(TEC_COLOR[k] || "--gris-suave") : C.fuente[k] || C.gris);
    const claves = Object.keys(grupoSeries), xg = M(D.generacion.x);
    const totMes = xg.map((_, i) => { const v = claves.map((k) => M(grupoSeries[k])[i]).filter((y) => y !== null && y !== undefined); return v.length ? v.reduce((a, b) => a + b, 0) : null; });
    const pct = S.unidad === "pct";
    $("cap-matriz").textContent = `Generación real mensual por ${S.agrupa === "tec" ? "tecnología" : "fuente"} (${pct ? "% del mes" : "GWh"})`;
    $("cap-participacion").textContent = `Participación por ${S.agrupa === "tec" ? "tecnología" : "fuente"} en los últimos ${S.periodo} meses`;
    G.dibujar($("g-matriz"), { x: xg, apiladas: true, dec: pct ? 1 : 0, suf: pct ? "%" : " GWh", sufEje1: pct ? "%" : "",
      series: claves.map((k) => B(k, M(grupoSeries[k]).map((v, i) => (pct ? (v === null || v === undefined || !totMes[i] ? null : (v / totMes[i]) * 100) : v)), colorDe(k))) });
    const totK = Object.fromEntries(claves.map((k) => [k, suma(grupoSeries[k])]));
    const tot = Object.values(totK).reduce((a, b) => a + b, 0);
    G.horizontal($("g-participacion"), claves.map((k) => ({ nombre: k, valor: tot ? (totK[k] / tot) * 100 : 0, color: colorDe(k) }))
      .sort((a, b) => b.valor - a.valor), { dec: 1, suf: "%", max: 100 });

    // disponibilidad
    const dp = D.disponibilidad;
    if (dp) {
      G.dibujar($("g-disp-tec"), { x: M(dp.x), apiladas: true, dec: 0, suf: " MW",
        series: Object.entries(dp.tecnologias).map(([t, v]) => B(t, M(v), cv(TEC_COLOR[t] || "--gris-suave"))) });
    } else G.vacio($("g-disp-tec"), "Este dato aparecerá con la próxima actualización.");
    tablaDisponibilidad();

    agentes(C);
    termicas();
    sicep();
    cnd();
    pruebas();
    comparativos();
    operacion();
    bolsaAgentes();
    cortoPlazo();
    medianoPlazo();
    reciente();

    const b = D.bolsa;
    G.dibujar($("g-bolsa"), { x: M(b.x), dec: 0, suf: " GWh", dec2: 0, suf2: " miles de millones de COP", sufEje2: "", series: [
      B("Energía comprada en bolsa (GWh)", M(b.gwh), C.azul), L("Valor (miles de millones de COP, eje derecho)", M(b.cop), C.navy, { eje: 2 })] });
    const c = D.contratos;
    G.dibujar($("g-cobertura"), { x: M(c.x), apiladas: true, dec: 0, suf: " GWh", dec2: 1, suf2: "%", series: [
      B("Demanda comercial no comprada en bolsa por comercializadores", M(c.demanda).map((v, i) => (v === null || M(c.bolsa_com || [])[i] == null ? null : v - M(c.bolsa_com)[i])), C.azul),
      B("Compras en bolsa de comercializadores", M(c.bolsa_com || []), C.claro),
      L("Cobertura: 100% − compras en bolsa de comercializadores ÷ demanda comercial (eje derecho)", M(c.cobertura), C.rojo, { eje: 2, dash: true })] });

    const rd = D.rest_diario;
    if (rd) {
      const c2 = conCierre(rd, ["ppp", "costo_unitario"]);
      const sinRest = c2.x.filter((f, i) => !hay(c2.costo_unitario[i]) && hay(c2.ppp[i]));
      $("cap-rest-diario").textContent = "Precio de bolsa nacional ponderado y costo unitario de restricciones, diario ($/kWh)" +
        (sinRest.length ? `. Días sin RestAliv publicado por XM: ${sinRest.slice(-6).map((f) => diaLargo(f).replace(/ de \d{4}$/, "")).join(", ")}` : "");
      G.dibujar($("g-rest-diario"), { x: c2.x, fechas: true, marca: c2.marca, dec: 1, suf: " $/kWh", dec2: 1, suf2: " $/kWh", series: [
        L("Precio de bolsa nacional ponderado (PPP)", c2.ppp, C.navy, { grosor: 1.8 }),
        L("Costo unitario de restricciones (eje derecho)", c2.costo_unitario, C.rojo, { eje: 2, grosor: 1.8 })] });
    } else G.vacio($("g-rest-diario"), "Este dato aparecerá con la próxima actualización.");
    const rt = D.rest_tarifa;
    if (rt) {
      G.dibujar($("g-rest-tarifa"), { x: M(rt.x), dec: 1, suf: " $/kWh", series: [
        B("Restricciones aliviadas (RestAliv) por kWh", M(rt.aliviadas), C.azul),
        B("Restricciones sin alivios (RestSinAliv) por kWh", M(rt.sin_alivio), C.claro),
        L("Precio de bolsa", M(rt.bolsa), C.navy, { grosor: 2.2 })] });
    } else G.vacio($("g-rest-tarifa"), "Este dato aparecerá con la próxima actualización.");
    const r = D.restricciones;
    const dd = ultimos(r.desv_dias || []).map((n, i) => `${M(r.x)[i]}: ${n}`).filter((t) => !t.endsWith(": 0"));
    const saltos = (r.saltos || []).filter((x) => M(r.x).includes(x.mes));
    $("cap-cargos").textContent = "Restricciones aliviadas, desviaciones y AGC (miles de millones de COP)" +
      (r.desv_dias ? `. Días con desviaciones publicadas: ${dd.join(", ")}` : "");
    puente();
    $("saltos-cargos").textContent = saltos.length
      ? "Cambios de más de 3 veces frente al mes anterior, por validar con XM: " +
        saltos.map((x) => `${x.serie.toLowerCase()} en ${x.mes} (×${G.fmt(x.factor, 2)})`).join("; ") + "."
      : "";
    G.dibujar($("g-cargos"), { x: M(r.x), dec: 1, suf: " miles de millones de COP", series: [
      B("Restricciones aliviadas", M(r.rest), C.azul), B("Desviaciones", M(r.desv), C.celeste), B("AGC", M(r.agc), C.navy)] });
  }

  // ---------------- proyección de demanda de la UPME (banda de proyecciones): 12 meses reales + el horizonte elegido
  function upme() {
    const C = paleta(), u = D.demanda.upme;
    const L = (n, v, c, extra) => Object.assign({ n, v, c, tipo: "linea" }, extra || {});
    const iMes = u.x.indexOf(D.meta.mes), i0 = Math.max(0, iMes - 11);
    const i1 = iMes < 0 ? u.x.length : Math.min(u.x.length, iMes + 1 + S.hsicep);
    const t = (a) => (a || []).slice(i0, i1), x = u.x.slice(i0, i1);
    const iSim = (u.fuente_medio || []).indexOf("SIMEM");
    $("cap-upme").textContent = "Demanda real del SIN y proyección de la UPME (GWh por mes)" +
      (iSim >= 0 ? `. Escenario medio de Sinergox hasta ${u.x[iSim - 1] || u.x[iSim]} y de SIMEM desde ${u.x[iSim]}` +
        (u.publicacion_simem ? ` (proyección de la UPME del ${u.publicacion_simem})` : "") + "; los escenarios alto y bajo solo los publica Sinergox" : "");
    G.dibujar($("g-upme"), { x, cero: false, dec: 0, suf: " GWh", series: [
      L("Real", t(u.real), C.azul, { grosor: 2.8 }), L("UPME escenario bajo", t(u.bajo), C.gris, { dash: true, grosor: 1.2 }),
      L("UPME escenario medio", t(u.medio), C.navy, { dash: true, grosor: 1.6 }), L("UPME escenario alto", t(u.alto), C.celeste, { dash: true, grosor: 1.2 })] });
  }

  // ---------------- puente de las restricciones sin alivios a las aliviadas (SIMEM 35d7ef)
  function puente() {
    const P = (D.restricciones || {}).puente, C = paleta(), sel = $("f-puente-mes");
    const meses = P && P.x ? P.x.map((m, i) => [m, i]).filter(([, i]) => hay(P.residuo[i])) : [];
    if (!meses.length) {
      G.vacio($("g-puente"), "SIMEM aún no publica los conceptos de restricciones de estos meses.");
      $("hallazgo-puente").textContent = ""; sel.innerHTML = ""; return;
    }
    if (!sel.dataset.listo) {
      sel.innerHTML = [...meses].reverse().map(([m]) => `<option value="${m}">${m}</option>`).join("");
      sel.dataset.listo = "1";
    }
    const i = P.x.indexOf(sel.value), mes = sel.value;
    const con = Object.values(P.conceptos || {}).map((c) => ({ n: c.n, v: c.v[i] })).filter((c) => hay(c.v) && Math.abs(c.v) >= 0.05)
      .sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
    const top = con.slice(0, 8), resto = con.slice(8), mas = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + G.fmt(Math.abs(v), 1);
    if (resto.length) top.push({ n: `Otros ${resto.length} conceptos`, v: resto.reduce((a, c) => a + c.v, 0) });
    const res = P.residuo[i];
    const pasos = [
      { nombre: "Restricciones sin alivios (RestSinAliv)", valor: P.sin_alivios[i], total: true, color: C.navy, texto: G.fmt(P.sin_alivios[i], 1) },
      ...top.map((c) => ({ nombre: c.n, valor: c.v, color: c.v > 0 ? C.rojo : C.verde, texto: mas(c.v) })),
      ...(Math.abs(res) >= 0.05 ? [{ nombre: "Diferencia no explicada por los conceptos de SIMEM", valor: res, color: C.gris, texto: mas(res) }] : []),
      { nombre: "Restricciones aliviadas (RestAliv)", valor: P.aliviadas[i], total: true, color: C.azul, texto: G.fmt(P.aliviadas[i], 1) },
    ];
    $("cap-puente").textContent = `Puente de las restricciones de ${mes}: en rojo lo que suma, en verde lo que resta (miles de millones de COP)`;
    G.cascada($("g-puente"), pasos, { csvValor: "Miles de millones de COP" });
    const suma = con.filter((c) => c.v > 0).reduce((a, c) => a + c.v, 0), resta = con.filter((c) => c.v < 0).reduce((a, c) => a + c.v, 0);
    $("hallazgo-puente").textContent = `En ${mes}, las restricciones sin alivios fueron ${G.fmt(P.sin_alivios[i], 1)} mil millones de COP; ` +
      `los conceptos de SIMEM sumaron ${G.fmt(suma, 1)} y restaron ${G.fmt(Math.abs(resta), 1)}, y las aliviadas quedaron en ${G.fmt(P.aliviadas[i], 1)}.` +
      (Math.abs(res) >= 0.05 ? ` Quedan ${mas(res)} mil millones que esos conceptos no explican.` : "") +
      (Math.abs(res) > 0.5 * Math.abs(P.aliviadas[i] - P.sin_alivios[i]) && Math.abs(P.aliviadas[i] - P.sin_alivios[i]) >= 0.5
        ? " Los conceptos de SIMEM explican menos de la mitad de la diferencia entre ambas métricas: tómelo como referencia mientras se valida la fuente." : "");
  }

  // ---------------- controles
  function marcarPeriodo() {
    document.querySelectorAll("[data-periodo]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.periodo === S.periodo)));
    document.querySelectorAll("[data-unidad]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.unidad === S.unidad)));
    document.querySelectorAll("[data-agrupa]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.agrupa === S.agrupa)));
    document.querySelectorAll("[data-vistadem]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.vistadem === S.vistadem)));
    document.querySelectorAll("[data-ventana]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.ventana === S.ventana)));
    document.querySelectorAll("[data-hsicep]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.hsicep === S.hsicep)));
  }
  function marcarTema() {
    const oscuro = document.documentElement.dataset.tema === "oscuro";
    const b = $("tema");
    b.setAttribute("aria-pressed", String(oscuro));
    b.textContent = oscuro ? "Modo claro" : "Modo oscuro";
  }
  function controles() {
    document.querySelectorAll("[data-periodo]").forEach((b) => b.addEventListener("click", () => {
      S.periodo = +b.dataset.periodo; guardar("mem-periodo", S.periodo); marcarPeriodo(); if (D) { graficos(); bandas(); }
    }));
    document.querySelectorAll("[data-unidad]").forEach((b) => b.addEventListener("click", () => {
      S.unidad = b.dataset.unidad; marcarPeriodo(); graficos();
    }));
    [["agrupa", "agrupa"], ["vistadem", "vistadem"]].forEach(([attr, k]) => document.querySelectorAll(`[data-${attr}]`).forEach((b) =>
      b.addEventListener("click", () => { S[k] = b.dataset[attr]; marcarPeriodo(); graficos(); })));
    ["fs-tec", "fs-buscar"].forEach((id) => $(id).addEventListener("input", () => D && tablaSeguridad()));
    ["fd-tec", "fd-buscar"].forEach((id) => $(id).addEventListener("input", () => D && tablaDisponibilidad()));
    ["fr-tec", "fr-buscar"].forEach((id) => $(id).addEventListener("input", () => D && reciente()));
    ["ft-comb", "ft-buscar"].forEach((id) => $(id).addEventListener("input", () => D && termicas()));
    ["fs-vinc", "fs-com"].forEach((id) => $(id).addEventListener("input", () => D && sicep()));
    $("f-puente-mes").addEventListener("change", () => D && puente());
    ["fp-tec", "fp-buscar"].forEach((id) => $(id).addEventListener("input", () => D && pruebas()));
    document.querySelectorAll("[data-hsicep]").forEach((b) => b.addEventListener("click", () => {
      S.hsicep = +b.dataset.hsicep; guardar("mem-hsicep", S.hsicep); marcarPeriodo(); if (D) { sicep(); upme(); bandas(); }
    }));
    $("dia-fecha").addEventListener("change", (ev) => { S.dia = ev.target.value; if (D) reciente(); });
    $("dia-ult").addEventListener("click", () => { if (D && D.reciente) { S.dia = ultimaFechaCon(D.reciente.precio, ventana(D.reciente.x)); reciente(); } });
    $("dia-max").addEventListener("click", () => {
      if (!D || !D.reciente) return;
      const xw = ventana(D.reciente.x), pw = ventana(D.reciente.precio);
      let k = -1; pw.forEach((v, j) => { if (hay(v) && (k < 0 || v > pw[k])) k = j; });
      if (k >= 0) { S.dia = xw[k]; reciente(); }
    });
    document.querySelectorAll("[data-ventana]").forEach((b) => b.addEventListener("click", () => {
      S.ventana = +b.dataset.ventana; guardar("mem-ventana", S.ventana); marcarPeriodo(); if (D) { reciente(); termicas(); operacion(); bandas(); }
    }));
    $("tema").addEventListener("click", () => {
      const t = document.documentElement.dataset.tema === "oscuro" ? "claro" : "oscuro";
      document.documentElement.dataset.tema = t; guardar("mem-tema", t); marcarTema(); if (D) graficos();
    });
    ["f-metrica", "f-actividad", "f-nivel", "f-top"].forEach((id) => $(id).addEventListener("change", () => agentes(paleta())));
    $("f-buscar").addEventListener("input", () => agentes(paleta()));
    ["fb-periodo", "fb-empresa", "fb-nivel", "fb-top"].forEach((id) => $(id).addEventListener("change", () => D && bolsaAgentes()));
    $("fb-negocio").addEventListener("change", () => { $("fb-empresa").value = ""; if (D) bolsaAgentes(); });
    $("fc-caso").addEventListener("change", () => D && cortoPlazo());
    document.querySelectorAll("[data-comparar]").forEach((b) => b.addEventListener("click", () => {
      S.comparar = b.dataset.comparar; guardar("mem-comparar", S.comparar); if (D) comparativos();
    }));
    document.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-csv]");
      if (b) { const id = b.dataset.csv, suf = /-d-/.test(id) ? S.dia : /-r-/.test(id) ? `${S.ventana}d` : /-t-|termicas/.test(id) ? `${S.ventana}d` : `${S.periodo}m`;
              G.csv($(id), `${id.replace(/^[gt]-/, "mem-")}-${suf}`); }
    });
    const enlaces = [...document.querySelectorAll(".navegacion a")];
    const obs = new IntersectionObserver((entradas) => entradas.forEach((en) => {
      if (en.isIntersecting) enlaces.forEach((a) => a.setAttribute("aria-current", a.hash === "#" + en.target.id ? "true" : "false"));
    }), { rootMargin: "-35% 0px -60% 0px" });
    document.querySelectorAll("main .seccion[id]").forEach((s) => obs.observe(s));
    const regla = [...document.querySelectorAll(".regla a")];
    const obsB = new IntersectionObserver((entradas) => entradas.forEach((en) => {
      if (!en.isIntersecting) return;
      regla.forEach((a) => a.setAttribute("aria-current", a.hash === "#" + en.target.id ? "true" : "false"));
      document.body.dataset.banda = en.target.id;
    }), { rootMargin: "-30% 0px -65% 0px" });
    // un enlace de la regla abre de inmediato el menú de su banda
    regla.forEach((a) => a.addEventListener("click", () => { document.body.dataset.banda = a.hash.slice(1); }));
    // alto del encabezado fijo: lo usan la barra fija de cada banda y el desplazamiento a las anclas
    const enc = document.querySelector(".encabezado");
    const altoEnc = () => document.documentElement.style.setProperty("--alto-encabezado", enc.offsetHeight + "px");
    altoEnc(); if (window.ResizeObserver) new ResizeObserver(altoEnc).observe(enc);
    document.querySelectorAll("main .banda[id]").forEach((b) => obsB.observe(b));
    let t;
    window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => D && graficos(), 150); });
  }

  if (![3, 6, 12].includes(S.periodo)) S.periodo = 12;
  if (![15, 30, 45].includes(S.ventana)) S.ventana = 45;
  if (![12, 24, 60].includes(S.hsicep)) S.hsicep = 24;
  marcarPeriodo(); marcarTema(); controles();
  fetch("data/mem.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((d) => { D = d; textos(); bandas(); estatuto(); graficos(); document.body.classList.remove("cargando"); })
    .catch(() => {
      document.body.classList.remove("cargando");
      $("titular-principal").textContent = "No se pudieron cargar los datos";
      $("contexto").textContent = "Vuelva a cargar la página en unos minutos. Si el problema sigue, revise la última ejecución de la tarea de actualización en GitHub (Actions).";
    });
})();
