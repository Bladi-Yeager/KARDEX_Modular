function esc(v){return String(v ?? "").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[ch]);}
function campo(label,name,type="text",attrs="required"){
  return '<label class="field">'+esc(label)+'<input type="'+type+'" name="'+name+'" '+attrs+'></label>';
}
function opciones(label,name,items){
  return '<label class="field">'+esc(label)+'<select name="'+name+'" required><option value="">Seleccionar</option>'+
    items.map(([id,txt])=>'<option value="'+esc(id)+'">'+esc(txt)+'</option>').join("")+'</select></label>';
}
function form(id,fields,submit){return '<form data-accion="'+id+'"><div class="form-grid">'+fields+'</div><div class="form-actions"><button class="btn btn-primary" type="submit">'+esc(submit)+'</button></div></form>';}
function panel(t,html){return '<section class="panel"><div class="panel-head"><h3>'+esc(t)+'</h3></div>'+html+'</section>';}
function tabla(cols,rows,vacio="Sin registros."){
  if(!rows.length)return '<p>'+esc(vacio)+'</p>';
  return '<div class="table-wrap"><table><thead><tr>'+cols.map(c=>'<th scope="col">'+esc(c)+'</th>').join("")+
    '</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
const bs=v=>v==null?"Por confirmar":new Intl.NumberFormat("es-BO",{minimumFractionDigits:2,maximumFractionDigits:2}).format(v);
const kg=v=>v==null?"Sin dato":new Intl.NumberFormat("es-BO",{maximumFractionDigits:3}).format(v);
const fecha=()=>campo("Fecha","fecha","date",'value="'+hoy+'" max="'+hoy+'" required');
const dinero=(nombre,etiqueta,req=true)=>campo(etiqueta,nombre,"number",'min="0" step=".01" '+(req?"required":""));
const peso=(nombre,etiqueta,min)=>campo(etiqueta,nombre,"number",'min="'+min+'" step=".001" required');

const hoy = new Intl.DateTimeFormat("sv-SE", {timeZone: "America/La_Paz"}).format(new Date());
let asignaciones = [];

export async function vista(seccion, api) {
  if(seccion==="pagos"){
    const [filas,comprobantes]=await Promise.all([api("/acopio/liquidaciones"),api("/acopio/pagos")]);
    const ref=r=>[r.id,"#"+r.id+" · finca "+r.finca+" · "+r.fecha+" · "+r.producto];
    const sinTitular=filas.filter(r=>!r.titular_confirmado && r.titular_finca);
    const conocidas=filas.filter(r=>r.titular_confirmado&&r.importe!=null);
    const sinImporte=filas.filter(r=>r.titular_confirmado&&r.importe==null);
    const porConciliar=conocidas.filter(r=>!r.pagos_completos);
    const check=t=>'<label><input type="checkbox" required>'+esc(t)+'</label>';
    return panel("Entregas e importes",tabla(["Entrega","Fecha","Finca","Entregó","Producto","Importe Bs","Pagos registrados Bs","Por cobrar Bs"],filas.map(r=>
      [r.id,r.fecha,r.finca,r.entregado_por,r.producto,bs(r.importe),bs(r.pagos_registrados),bs(r.por_cobrar)])))+
      (sinTitular.length?panel("Verificar titular histórico",form("titular",opciones("Entrega y cuenta titular actual","par",sinTitular.map(r=>
      [r.id+","+r.titular_finca,ref(r)[1]+" · "+r.nombre_titular]))+check("Verifiqué en el respaldo que esta entrega pertenece a este titular."),"Confirmar titular")):"")+
      (sinImporte.length?panel("Confirmar importe histórico",form("importe",opciones("Entrega","id",sinImporte.map(ref))+dinero("importe_bs","Importe documentado (Bs)")+
      campo("Referencia del respaldo","referencia","text",'maxlength="60" required'),"Guardar importe")):"")+
      (conocidas.length?panel("Registrar un pago efectuado",form("pagar",opciones("Entrega","id",conocidas.map(ref))+fecha()+dinero("monto_bs","Pago (Bs)")+
      campo("Referencia del comprobante","referencia","text",'maxlength="60" required'),"Registrar pago")):"")+
      (comprobantes.length?panel("Pagos documentados",tabla(["Entrega","Fecha de pago","Comprobante","Pago Bs"],comprobantes.map(p=>[p.entrega,p.fecha,p.referencia,bs(p.monto_bs)]))):"")+
      (porConciliar.length?panel("Conciliar pagos",form("conciliar",opciones("Entrega","id",porConciliar.map(ref))+
      check("Verifiqué que están registrados todos los pagos de esta entrega, incluso si son cero."),"Confirmar historial de pagos")):"");
  }
  if(seccion==="recepcion"){
    const [fincas,catalogo,planta]=await Promise.all([api("/acopio/fincas"),api("/inventario/productos"),api("/acopio/planta")]);
    asignaciones = fincas;
    const cultivos=catalogo.filter(p=>p.unidad==="kg"&&["Café","Té","Flor de Jamaica"].includes(p.nombre));
    return panel("Recibir materia prima",form("recibir",opciones("Finca y agricultor","finca_id",fincas.map(f=>[f.id,"N.º "+f.numero+" · "+f.agricultor]))+
      opciones("Producto","producto_id",cultivos.map(p=>[p.id,p.nombre]))+fecha()+campo("Código de lote","codigo","text",'maxlength="30" required')+
      peso("recibida","Kg frescos recibidos",".001")+campo("Kg rechazados","rechazada","number",'min="0" step=".001" value="0" required')+
      campo("Motivo si hubo rechazo","motivo_rechazo","text",'maxlength="200"')+dinero("monto_bs","Importe registrado (Bs), si se conoce",false)+
      campo("Comprobante","doc","text",'maxlength="30"'),"Confirmar recepción"))+
      panel("Recepciones en kilogramos",tabla(["Fecha de ingreso","N.º de lote","Finca","Agricultor","Producto","Kg recibidos","Kg aceptados"],
        planta.lotes.map(l=>[l.fecha,l.codigo,l.finca,l.entregado_por,l.producto,kg(l.recibido),kg(l.aceptado)])));
  }
  if(seccion==="secado"){
    const datos=await api("/acopio/planta");
    return panel("Registrar secado",form("secar",opciones("Lote de origen","id",datos.lotes.map(l=>[l.id,l.codigo+" · "+l.producto+" · "+l.fecha]))+
      fecha()+peso("kg_frescos","Kg frescos que entran al secado",".001")+peso("kg_secos","Kg secos obtenidos","0")+
      campo("Proceso realizado","proceso","text",'minlength="2" maxlength="200" required')+campo("Referencia de la tanda","referencia","text",'maxlength="60" required'),"Registrar secado"))+
      panel("Secados registrados",tabla(["Fecha","Lote","Referencia","Proceso","Kg frescos procesados","Kg secos obtenidos"],datos.secados.map(s=>
      [s.fecha,s.lote,s.referencia,s.proceso,kg(s.kg_frescos),kg(s.kg_secos)])));
  }
  throw new Error("Sección no reconocida.");
}

export async function guardar(formulario, api) {
  const datos = Object.fromEntries(new FormData(formulario));
  const accion = formulario.dataset.accion;
  let ruta;
  if (accion === "recibir") {
    datos.agricultor_id = asignaciones.find(f => f.id === Number(datos.finca_id))?.agricultor_id;
    for (const campo of ["monto_bs", "doc", "motivo_rechazo"]) {
      if (datos[campo] === "") delete datos[campo];
    }
    ruta = "/acopio/recepciones";
  } else if (accion === "titular") {
    const [entrega, agricultor] = datos.par.split(",");
    return api("/acopio/historicas/" + entrega + "/titular", {
      method: "POST", body: JSON.stringify({agricultor_id: agricultor})
    });
  } else {
    const id = datos.id;
    delete datos.id;
    const destinos = {secar: ["lotes", "secados"], pagar: ["entregas", "pagos"],
      importe: ["entregas", "importe"], conciliar: ["entregas", "conciliar"]};
    const [grupo, operacion] = destinos[accion];
    ruta = "/acopio/" + grupo + "/" + id + "/" + operacion;
  }
  return api(ruta, {method: "POST", body: accion === "conciliar" ? undefined : JSON.stringify(datos)});
}
