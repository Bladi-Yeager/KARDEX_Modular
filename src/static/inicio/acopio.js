(() => {
  const nombres = { kg: "kg", unidad: "piezas", caja: "cajas" };
  const numero = new Intl.NumberFormat("es-BO", { maximumFractionDigits: 3 });
  const etiqueta = (unidad) => nombres[unidad] || "kg";
  const cantidad = (valor, unidad) => valor == null ? "—" : numero.format(valor) + " " + etiqueta(unidad);

  function comprobante(datos) {
    let dialog = document.getElementById("comprobante-recepcion");
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.id = "comprobante-recepcion";
      dialog.setAttribute("aria-labelledby", "comprobante-titulo");
      dialog.innerHTML = '<article><h2 id="comprobante-titulo">Comprobante de recepción</h2><dl></dl></article>' +
        '<div class="comprobante-acciones"><button type="button">Cerrar</button><button type="button">Imprimir comprobante</button></div>';
      const [cerrar, imprimir] = dialog.querySelectorAll("button");
      cerrar.addEventListener("click", () => dialog.close());
      imprimir.addEventListener("click", () => window.print());
      dialog.addEventListener("close", () => document.body.classList.remove("imprimir-comprobante"));
      document.body.append(dialog);
    }
    const campos = [
      ["Recepción", "#" + datos.id], ["Fecha", datos.fecha_recepcion], ["Finca", datos.finca],
      ["Cosechero", datos.cosechero], ["Producto", datos.producto], ["Lote", datos.codigo_lote],
      ["Documento", datos.documento_recepcion], ["Recibida", cantidad(datos.recibida, datos.unidad)],
      ["Rechazada", cantidad(datos.rechazada, datos.unidad)], ["Aceptada", cantidad(datos.cantidad, datos.unidad)],
      ["Monto registrado (Bs)", datos.monto_bs == null ? null : numero.format(datos.monto_bs)],
      ["Motivo del rechazo", datos.motivo_rechazo],
      ["Medición adicional de la entrega", datos.cantidad_secundaria == null ? null :
        cantidad(datos.cantidad_secundaria, datos.unidad_secundaria)]
    ];
    const lista = dialog.querySelector("dl");
    lista.replaceChildren();
    for (const [titulo, valor] of campos) {
      if (valor == null || valor === "") continue;
      const fila = document.createElement("div");
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = titulo;
      detail.textContent = valor;
      fila.append(term, detail);
      lista.append(fila);
    }
    document.body.classList.add("imprimir-comprobante");
    dialog.showModal();
  }

  function ejemplosKardex(rol, api) {
    const portal = rol === "agricultor";
    const panel = document.createElement("details");
    panel.className = {agricultor: "tabla-caja", direccion: "card"}[rol] || "panel";
    const titulo = document.createElement("summary");
    titulo.textContent = "Ver 4 ejemplos del Kardex 2020";
    const contenido = document.createElement("div");
    contenido.className = {agricultor: "tabla-scroll", direccion: "scroll"}[rol] || "table-wrap";
    contenido.setAttribute("aria-live", "polite");
    panel.append(titulo, contenido);
    let cargando = false;
    panel.addEventListener("toggle", async () => {
      if (!panel.open || cargando || contenido.querySelector("table")) return;
      cargando = true;
      contenido.textContent = "Cargando ejemplos…";
      try {
        const filas = await api("/acopio/ejemplos/" + rol);
        const tabla = document.createElement("table");
        if (portal) tabla.className = "tabla";
        tabla.createCaption().textContent = "Ejemplos históricos de las planillas de Excel";
        const cabecera = tabla.createTHead().insertRow();
        for (const columna of ["Fecha", "Registro", "Cantidad (kg)", "Referencia", "Origen en Excel"]) {
          const th = document.createElement("th");
          th.scope = "col";
          th.textContent = columna;
          cabecera.append(th);
        }
        const cuerpo = tabla.createTBody();
        for (const dato of filas) {
          const fila = cuerpo.insertRow();
          const fecha = dato.fecha.split("-").reverse().join("/");
          const origen = dato.libro + " · " + dato.hoja + " · fila " + dato.fila;
          for (const valor of [fecha, dato.registro, numero.format(dato.cantidad_kg), dato.referencia || "—", origen]) {
            fila.insertCell().textContent = valor;
          }
        }
        contenido.replaceChildren(tabla);
      } catch (error) {
        contenido.textContent = error.message + " Cierra y vuelve a abrir para reintentar.";
      } finally { cargando = false; }
    });
    return panel;
  }

  window.acopio = { etiqueta, cantidad, comprobante, ejemplosKardex };
})();
