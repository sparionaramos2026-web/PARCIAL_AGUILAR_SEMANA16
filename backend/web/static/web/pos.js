// POS: búsqueda, conversión de presentaciones, carrito, cliente con Factiliza y cobro.
(() => {
  const $ = (id) => document.getElementById(id);
  const veCompras = JSON.parse($("ve-compras").textContent);
  const csrf = document.cookie.split("; ").find((c) => c.startsWith("csrftoken="))?.split("=")[1] || "";

  const estado = { resultados: [], indice: -1, producto: null, presentacion: null, carrito: [], cliente: null };

  async function api(url, opciones = {}) {
    const resp = await fetch(url, {
      ...opciones,
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf, ...(opciones.headers || {}) },
      credentials: "same-origin",
    });
    const datos = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(datos.detail || Object.values(datos).flat().join(" ") || `Error ${resp.status}`);
    return datos;
  }

  const almacenId = () => Number($("almacen").value);
  const dinero = (n) => (Math.round(n * 100) / 100).toFixed(2);
  const r2 = (n) => Math.round((n + Number.EPSILON) * 100) / 100;

  // ---------- Búsqueda ----------
  let temporizador;
  $("buscar").addEventListener("input", () => {
    clearTimeout(temporizador);
    temporizador = setTimeout(buscar, 150);
  });

  // Cada búsqueda lleva un número; una respuesta atrasada no reabre la lista.
  let ultimaBusqueda = 0;
  async function buscar() {
    const q = $("buscar").value.trim();
    const n = ++ultimaBusqueda;
    if (q.length < 2) return mostrarResultados([]);
    let lista = [];
    try {
      lista = await api(`/api/v1/productos/buscar/?q=${encodeURIComponent(q)}&almacen=${almacenId()}`);
    } catch (e) { /* sin resultados */ }
    if (n === ultimaBusqueda) mostrarResultados(lista);
  }

  function mostrarResultados(lista) {
    estado.resultados = lista;
    estado.indice = lista.length ? 0 : -1;
    const ul = $("resultados");
    ul.innerHTML = "";
    lista.forEach((p, i) => {
      const li = document.createElement("li");
      li.setAttribute("role", "option");
      li.innerHTML = `<span>${esc(p.nombre)}</span><span class="cod">${esc(p.codigo)}</span>`;
      li.addEventListener("mousedown", (e) => { e.preventDefault(); elegir(i); });
      ul.appendChild(li);
    });
    ul.hidden = !lista.length;
    $("buscar").setAttribute("aria-expanded", String(!!lista.length));
    marcar();
  }

  function marcar() {
    [...$("resultados").children].forEach((li, i) => li.setAttribute("aria-selected", String(i === estado.indice)));
  }

  $("buscar").addEventListener("keydown", (e) => {
    const n = estado.resultados.length;
    if (e.key === "ArrowDown" && n) { e.preventDefault(); estado.indice = (estado.indice + 1) % n; marcar(); }
    else if (e.key === "ArrowUp" && n) { e.preventDefault(); estado.indice = (estado.indice - 1 + n) % n; marcar(); }
    else if (e.key === "Enter") {
      e.preventDefault();
      // Con texto escrito, Enter busca y elige: nunca vuelve a agregar el producto anterior.
      if ($("buscar").value.trim()) {
        clearTimeout(temporizador);
        buscar().then(() => { if (estado.indice >= 0) elegir(estado.indice); });
      } else agregar();
    } else if (e.key === "Escape") { $("resultados").hidden = true; }
  });

  function elegir(i) {
    ultimaBusqueda++;  // invalida búsquedas en curso
    estado.producto = estado.resultados[i];
    estado.presentacion = estado.producto.presentaciones.find((p) => p.es_base) || estado.producto.presentaciones[0];
    $("resultados").hidden = true;
    $("buscar").value = "";
    pintarProducto();
    $("cantidad").focus();
    $("cantidad").select();
  }

  // ---------- Producto elegido ----------
  function pintarProducto() {
    const p = estado.producto;
    $("elegido").hidden = !p;
    $("sin-producto").hidden = !!p;
    if (!p) return;
    $("el-nombre").textContent = p.nombre;
    $("el-codigo").textContent = `${p.codigo} · se vende por ${p.unidad_base}`;
    const cont = $("el-presentaciones");
    cont.innerHTML = "";
    p.presentaciones.forEach((pr) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-pressed", String(pr.id === estado.presentacion.id));
      b.innerHTML = `${esc(pr.nombre)}<span class="precio">S/ ${dinero(Number(pr.precio_venta))}</span>`;
      b.addEventListener("click", () => { estado.presentacion = pr; pintarProducto(); });
      cont.appendChild(b);
    });
    const etiquetas = $("el-stock");
    etiquetas.innerHTML = "";
    p.stock.forEach((s) => {
      const d = document.createElement("div");
      d.className = "etiqueta" + (s.almacen_id === almacenId() ? " elegido" : "") + (s.critico ? " bajo" : "");
      d.innerHTML = `<div class="almacen">${esc(s.almacen)}</div>
        <div class="cantidad">${esc(s.por_presentacion[estado.presentacion.id])}</div>
        <div class="base">${num(s.cantidad)} ${esc(p.unidad_base)} · mínimo ${num(s.stock_minimo)}</div>`;
      etiquetas.appendChild(d);
    });
    validarCantidad();
  }

  function disponible() {
    const p = estado.producto;
    const s = p.stock.find((x) => x.almacen_id === almacenId());
    const enCarrito = estado.carrito.filter((l) => l.producto_id === p.id)
      .reduce((a, l) => a + l.cantidad * l.factor, 0);
    return (s ? Number(s.cantidad) : 0) - enCarrito;
  }

  function validarCantidad() {
    if (!estado.producto) return false;
    const cant = Number($("cantidad").value);
    const factor = Number(estado.presentacion.factor);
    const libre = disponible();
    const ok = cant > 0 && cant * factor <= libre;
    $("btn-agregar").disabled = !ok;
    const nombreAlmacen = $("almacen").selectedOptions[0].text;
    $("aviso-stock").textContent = ok || !(cant > 0) ? "" :
      `Stock insuficiente en ${nombreAlmacen}: quedan ${num(libre)} ${estado.producto.unidad_base}` +
      (factor > 1 ? ` (${Math.floor(libre / factor)} × ${estado.presentacion.nombre}).` : ".");
    return ok;
  }

  $("cantidad").addEventListener("input", validarCantidad);
  $("cantidad").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); agregar(); } });
  $("btn-agregar").addEventListener("click", agregar);
  $("almacen").addEventListener("change", () => {
    if (estado.carrito.length && !confirm("Cambiar de almacén vacía la venta actual. ¿Continuar?")) return;
    estado.carrito = [];
    pintarCarrito();
    pintarProducto();
  });

  function agregar() {
    if (!validarCantidad()) return;
    const p = estado.producto, pr = estado.presentacion;
    const cant = Number($("cantidad").value);
    const linea = estado.carrito.find((l) => l.presentacion_id === pr.id);
    if (linea) linea.cantidad += cant;
    else estado.carrito.push({ presentacion_id: pr.id, producto_id: p.id, nombre: p.nombre, presentacion: pr.nombre,
      precio: Number(pr.precio_venta), factor: Number(pr.factor), cantidad: cant });
    $("cantidad").value = 1;
    pintarCarrito();
    validarCantidad();
    $("buscar").focus();
  }

  function pintarCarrito() {
    const tb = $("carrito");
    tb.innerHTML = "";
    if (!estado.carrito.length) tb.innerHTML = `<tr><td class="vacio" colspan="4">Sin productos.</td></tr>`;
    let total = 0, gravada = 0;
    estado.carrito.forEach((l, i) => {
      const t = r2(l.precio * l.cantidad);
      total += t;
      gravada += r2(t / 1.18);
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${esc(l.nombre)}<br><small class="cod">${l.cantidad} × ${esc(l.presentacion)} a S/ ${dinero(l.precio)}</small></td>
        <td class="num precio">${dinero(t)}</td>
        <td><button class="quitar" aria-label="Quitar ${esc(l.nombre)}">×</button></td>`;
      tr.querySelector("button").addEventListener("click", () => { estado.carrito.splice(i, 1); pintarCarrito(); validarCantidad(); });
      tb.appendChild(tr);
    });
    $("t-total").textContent = dinero(total);
    $("t-gravada").textContent = dinero(gravada);
    $("t-igv").textContent = dinero(total - gravada);
    $("btn-cobrar").disabled = !estado.carrito.length;
  }

  // ---------- Cliente ----------
  const tipo = () => document.querySelector("input[name=tipo]:checked").value;
  document.querySelectorAll("input[name=tipo]").forEach((r) => r.addEventListener("change", () => {
    $("doc-label").textContent = tipo() === "01" ? "RUC del cliente (11 dígitos)" : "DNI del cliente (vacío = clientes varios)";
    estado.cliente = null;
    $("cliente-info").textContent = "";
    $("nombre").hidden = true;
  }));
  $("btn-doc").addEventListener("click", consultarDoc);
  $("doc").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); consultarDoc(); } });
  $("doc").addEventListener("input", () => { estado.cliente = null; $("cliente-info").textContent = ""; });

  async function consultarDoc() {
    const doc = $("doc").value.trim();
    if (!doc) return;
    const ruta = doc.length === 11 ? "ruc" : "dni";
    $("cliente-info").textContent = "Consultando…";
    try {
      const d = await api(`/api/v1/consultas/${ruta}/${doc}/`);
      estado.cliente = d;
      $("nombre").hidden = true;
      $("cliente-info").textContent = `${d.razon_social}${d.direccion ? " · " + d.direccion : ""}` +
        (d.advertencia ? ` — ${d.advertencia}` : "");
    } catch (e) {
      estado.cliente = null;
      $("nombre").hidden = false;
      $("nombre").focus();
      $("cliente-info").textContent = `${e.message} Puede escribir el nombre a mano.`;
    }
  }

  function datosCliente() {
    const doc = $("doc").value.trim();
    if (tipo() === "03" && !doc) return { tipo_documento: "-" };
    const td = doc.length === 11 ? "6" : "1";
    return {
      tipo_documento: td, numero_documento: doc,
      razon_social: estado.cliente?.razon_social || $("nombre").value.trim(),
      direccion: estado.cliente?.direccion || "",
    };
  }

  // ---------- Cobro ----------
  $("btn-cobrar").addEventListener("click", cobrar);
  document.addEventListener("keydown", (e) => {
    if (e.key === "F2") { e.preventDefault(); if (!$("btn-cobrar").disabled) cobrar(); }
  });

  async function cobrar() {
    const b = $("btn-cobrar");
    b.disabled = true;
    b.textContent = "Registrando…";
    try {
      const r = await api("/api/v1/ventas/", {
        method: "POST",
        body: JSON.stringify({
          almacen_id: almacenId(), tipo_comprobante: tipo(), cliente: datosCliente(),
          items: estado.carrito.map((l) => ({ presentacion_id: l.presentacion_id, cantidad: l.cantidad })),
        }),
      });
      mostrarComprobante(r);
      r.alertas.forEach(mostrarAlerta);
      estado.carrito = [];
      estado.cliente = null;
      $("doc").value = "";
      $("nombre").value = "";
      $("nombre").hidden = true;
      $("cliente-info").textContent = "";
      pintarCarrito();
      refrescarProducto();
    } catch (e) {
      alert(e.message);
      b.disabled = false;
    } finally {
      b.innerHTML = "Cobrar <kbd>F2</kbd>";
    }
  }

  async function refrescarProducto() {
    if (!estado.producto) return;
    const lista = await api(`/api/v1/productos/buscar/?q=${encodeURIComponent(estado.producto.codigo)}`).catch(() => []);
    const nuevo = lista.find((p) => p.id === estado.producto.id);
    if (nuevo) { estado.producto = nuevo; pintarProducto(); }
  }

  function mostrarComprobante(r) {
    const c = r.comprobante;
    $("m-tipo").textContent = c.tipo === "01" ? "Factura electrónica" : "Boleta de venta electrónica";
    $("m-codigo").textContent = c.codigo;
    $("m-estado").textContent = { ACEPTADO: "Aceptado por SUNAT", ENVIADO: "Enviado, esperando SUNAT",
      PENDIENTE_ENVIO: "Pendiente de envío", RECHAZADO: "Rechazado" }[c.estado] || c.estado;
    $("m-estado").className = `estado ${c.estado}`;
    $("m-desc").textContent = c.sunat_descripcion || "";
    $("m-obs").hidden = !c.sunat_observaciones;
    $("m-obs").textContent = c.sunat_observaciones ? `Observación: ${c.sunat_observaciones}` : "";
    $("m-total").textContent = `Total S/ ${r.total}`;
    $("m-letras").textContent = c.monto_letras;
    const enlaces = $("m-enlaces");
    enlaces.innerHTML = "";
    enlaces.innerHTML = `<a class="boton chico" href="${c.ver}?imprimir=1" target="_blank">Imprimir ticket</a>`;
    if (c.enlace) enlaces.innerHTML += `<a class="boton secundario chico" href="${c.enlace}" target="_blank" rel="noopener">Ver en ${esc(c.proveedor === "FACTILIZA" ? "Factiliza" : "Nubefact")}</a>`;
    if (c.enlace_pdf) enlaces.innerHTML += `<a class="boton secundario chico" href="${c.enlace_pdf}" target="_blank" rel="noopener">PDF</a>`;
    const qr = $("m-qr");
    qr.hidden = !c.qr;
    if (c.qr) qr.src = c.qr;
    $("modal").showModal();
  }

  $("modal").addEventListener("close", () => $("buscar").focus());

  // Aviso persistente de stock mínimo con botón para generar la orden (RNF-12)
  function mostrarAlerta(a) {
    const div = document.createElement("div");
    div.className = "aviso-minimo nuevo";
    div.setAttribute("role", "alert");
    div.innerHTML = `<div><strong>${esc(a.producto)} bajo el mínimo en ${esc(a.almacen)} (${num(a.stock_actual)} / ${num(a.stock_minimo)})</strong>
      Pedido sugerido: ${num(a.cantidad_sugerida)} × ${esc(a.presentacion_compra)}</div>
      <button class="boton aviso">Generar orden de compra</button>`;
    const btn = div.querySelector("button");
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        const oc = await api(`/api/v1/alertas/${a.id}/generar-oc/`, { method: "POST" });
        if (veCompras) { window.location.href = `/compras/${oc.orden_id}/`; return; }
        btn.replaceWith(Object.assign(document.createElement("span"), { textContent: `Orden ${oc.codigo} creada para el almacenero.` }));
      } catch (e) {
        alert(e.message);
        btn.disabled = false;
      }
    });
    $("avisos").prepend(div);
  }

  function num(v) { return Number(v).toLocaleString("es-PE", { maximumFractionDigits: 2 }); }
  function esc(s) { return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
})();
