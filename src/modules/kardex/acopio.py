from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.demo_data import EJEMPLOS_KARDEX
from src.core.fechas import hoy_bolivia
from src.core.migrate import CULTIVOS_ACOPIO
from src.modules.auth.infrastructure.models_db import UsuarioDB
from src.modules.auth.infrastructure.presentation.dependencies import require_roles
from src.modules.auth.domain.models import rol_efectivo
from src.modules.inventory.infrastructure.models_db import FincaDB, LoteDB, ProductoDB
from src.modules.kardex.application.dtos import Bs, Cantidad, RecepcionCreate
from src.modules.kardex.infrastructure.models_db import (
    CosechaDB, EntregaTitularDB, MovimientoDB, PagoAgricultorDB, SecadoDB,
)
from src.modules.kardex.infrastructure.repository_impl import MovimientoRepositoryImpl
from src.modules.supliers.infrastructure.models_db import CosecheroDB

router = APIRouter(prefix="/acopio", tags=["Registro de productores"])
admin = require_roles("admin")
operador = require_roles("operador")
agricultor = require_roles("cliente")
Ref = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class Entrada(RecepcionCreate):
    finca_id: int = Field(gt=0)
    producto_id: int = Field(gt=0)
    agricultor_id: int = Field(gt=0)
    recibida: Cantidad = Field(gt=0)


class Secado(BaseModel):
    fecha: date
    referencia: Ref
    kg_frescos: Cantidad = Field(gt=0)
    kg_secos: Cantidad
    proceso: Texto


class Abono(BaseModel):
    fecha: date
    referencia: Ref
    monto_bs: Bs = Field(gt=0)


class Titular(BaseModel):
    agricultor_id: int = Field(gt=0)


class Importe(BaseModel):
    importe_bs: Bs
    referencia: Ref


def fecha_valida(fecha, ingreso):
    if not ingreso <= fecha <= hoy_bolivia():
        raise HTTPException(422, "La fecha debe estar entre la recepción y hoy.")


@router.get("/fincas")
def fincas_de_acopio(db: Session = Depends(get_db), actor=Depends(operador)):
    filas = (db.query(FincaDB, UsuarioDB).join(UsuarioDB, UsuarioDB.id == FincaDB.usuario_id)
             .filter(FincaDB.activo.is_(True), UsuarioDB.activo.is_(True)).order_by(FincaDB.numero))
    return [dict(id=f.id, numero=f.numero, nombre=f.nombre, agricultor_id=u.id, agricultor=u.nombre_completo)
            for f, u in filas if rol_efectivo(u.rol) == "cliente"]


@router.post("/recepciones", status_code=201)
def recibir(data: Entrada, db: Session = Depends(get_db), actor=Depends(operador)):
    repo = MovimientoRepositoryImpl(db)
    repo._bloquear()
    finca = db.get(FincaDB, data.finca_id, with_for_update=True)
    productor = db.get(UsuarioDB, data.agricultor_id, with_for_update=True)
    if (not finca or not finca.activo or finca.usuario_id != data.agricultor_id
            or not productor or not productor.activo or rol_efectivo(productor.rol) != "cliente"):
        raise HTTPException(409, "La finca y el agricultor deben tener una asignación activa.")
    producto = db.get(ProductoDB, data.producto_id)
    if not producto or producto.nombre not in CULTIVOS_ACOPIO or producto.unidad != "kg":
        raise HTTPException(422, "Selecciona café, té o flor de Jamaica en kilogramos.")
    if data.fecha > hoy_bolivia():
        raise HTTPException(422, "La fecha de recepción no puede ser futura.")
    cosechero = (db.query(CosecheroDB).filter_by(usuario_id=productor.id, activo=True)
                 .order_by(CosecheroDB.id).first())
    if not cosechero:
        cosechero = CosecheroDB(nombre=productor.nombre_completo, usuario_id=productor.id)
        db.add(cosechero)
        db.flush()
    cosecha = CosechaDB(fecha=data.fecha, finca_id=finca.id, cosechero_id=cosechero.id,
                        producto_id=producto.id, tipo_cosecha=producto.nombre, cantidad=data.recibida,
                        kg=data.recibida, monto_bs=0, borrador=True)
    db.add(cosecha)
    db.flush()
    resultado = repo.recibir(cosecha.id, data, actor.id)
    return {"cosecha_id": cosecha.id, "lote_id": resultado["lote_id"], "aceptada": resultado["aceptada"]}


@router.get("/planta")
def planta(db: Session = Depends(get_db), actor=Depends(operador)):
    lotes = (db.query(LoteDB, CosechaDB, ProductoDB, FincaDB.numero, CosecheroDB.nombre)
             .join(CosechaDB, CosechaDB.id == LoteDB.cosecha_id)
             .join(FincaDB, FincaDB.id == CosechaDB.finca_id).join(CosecheroDB, CosecheroDB.id == CosechaDB.cosechero_id)
             .join(ProductoDB, ProductoDB.id == LoteDB.producto_id)
             .filter(ProductoDB.unidad == "kg").order_by(LoteDB.fecha_ingreso.desc(), LoteDB.id.desc()))
    return {"lotes": [dict(id=l.id, codigo=l.codigo, fecha=l.fecha_ingreso, producto=p.nombre,
                           finca=numero,entregado_por=nombre,recibido=c.recibida,
                           aceptado=c.cantidad if c.cantidad is not None else c.kg) for l,c,p,numero,nombre in lotes],
            "secados": [dict(lote=codigo, fecha=s.fecha, referencia=s.referencia, kg_frescos=s.kg_frescos,
                            kg_secos=s.kg_secos, proceso=s.proceso)
                       for s,codigo in db.query(SecadoDB,LoteDB.codigo).join(LoteDB,LoteDB.id==SecadoDB.lote_id)
                       .order_by(SecadoDB.fecha.desc(),SecadoDB.id.desc())]}


@router.post("/lotes/{lote_id}/secados", status_code=201)
def secar(lote_id: int, data: Secado, db: Session = Depends(get_db), actor=Depends(operador)):
    repo = MovimientoRepositoryImpl(db)
    repo._bloquear()
    lote = db.get(LoteDB, lote_id, with_for_update=True)
    if not lote or not lote.cosecha_id:
        raise HTTPException(404,"Selecciona un lote con recepción confirmada.")
    producto = db.get(ProductoDB,lote.producto_id) if lote.producto_id else None
    if not producto or producto.unidad != "kg" or data.kg_secos > data.kg_frescos:
        raise HTTPException(422,"Revisa la unidad del lote y ambos pesos de secado.")
    fecha_valida(data.fecha,lote.fecha_ingreso)
    secado = SecadoDB(lote_id=lote.id, registrado_por=actor.id, **data.model_dump())
    db.add(secado)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(409,"La referencia de secado ya existe en este lote.") from exc
    movimiento = repo._movimiento(producto, Decimal(0), data.kg_frescos, fecha=data.fecha,
        detalle="Consumo de materia prima", lote_id=lote.id, finca_id=lote.finca_id,
        doc=None, registrado_por=actor.id, tipo="secado")
    repo._guardar(movimiento,producto)
    return {"id":secado.id,"lote":lote.codigo,"kg_secos":secado.kg_secos}


def filas_entregas(db, usuario=None, mes=None):
    pagos = (db.query(PagoAgricultorDB.cosecha_id.label("id"),func.sum(PagoAgricultorDB.monto_bs).label("total"))
             .group_by(PagoAgricultorDB.cosecha_id).subquery())
    q = (db.query(CosechaDB,FincaDB,LoteDB,ProductoDB,EntregaTitularDB,CosecheroDB,pagos.c.total)
         .join(FincaDB,FincaDB.id==CosechaDB.finca_id).join(CosecheroDB,CosecheroDB.id==CosechaDB.cosechero_id)
         .outerjoin(LoteDB,LoteDB.cosecha_id==CosechaDB.id).outerjoin(ProductoDB,ProductoDB.id==CosechaDB.producto_id)
         .outerjoin(EntregaTitularDB,EntregaTitularDB.cosecha_id==CosechaDB.id)
         .outerjoin(pagos,pagos.c.id==CosechaDB.id).filter(CosechaDB.borrador.is_(False)))
    fecha = func.coalesce(LoteDB.fecha_ingreso,CosechaDB.fecha)
    if usuario is not None:
        q=q.filter(FincaDB.usuario_id==usuario,func.coalesce(EntregaTitularDB.usuario_id,CosecheroDB.usuario_id)==usuario)
    if mes:
        inicio=date.fromisoformat(mes+"-01")
        fin=date(inicio.year + (inicio.month==12), inicio.month%12+1, 1)
        q=q.filter(fecha>=inicio,fecha<fin)
    rows=[]
    for c,f,l,p,t,persona,pagado in q.order_by(fecha.desc(),CosechaDB.id.desc()):
        conocido = t.importe_conocido if t else c.monto_bs>0
        importe = c.monto_bs if conocido else None
        pagos_completos = bool(t and t.pagos_verificados)
        pagos_registrados = pagado or Decimal(0)
        row=dict(id=c.id,fecha=l.fecha_ingreso if l else c.fecha,finca=f.numero,
                 producto=p.nombre if p else c.tipo_cosecha, unidad=p.unidad if p else "kg",
                 kg_frescos=c.recibida if not p or p.unidad=="kg" else None,
                 aceptada=c.cantidad if c.cantidad is not None else c.kg,importe=importe,
                 pagos_registrados=pagos_registrados,pagos_completos=pagos_completos,
                 por_cobrar=importe-pagos_registrados if pagos_completos and conocido else None)
        if usuario is None:
            propietario=db.get(UsuarioDB,f.usuario_id) if f.usuario_id else None
            row.update(titular_confirmado=t is not None, titular_finca=f.usuario_id, entregado_por=persona.nombre,
                       nombre_titular=propietario.nombre_completo if propietario else None)
        rows.append(row)
    return rows


@router.get("/mis-entregas")
def mis_entregas(mes: str=Query(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"),db: Session=Depends(get_db),actor=Depends(agricultor)):
    if mes > "9998-12":
        raise HTTPException(422,"Año fuera de rango.")
    rows=filas_entregas(db,actor.id,mes)
    def sumar(campo):
        valores=[r[campo] for r in rows]
        return sum(valores) if all(v is not None for v in valores) else None
    return {"mes":mes,"entregas":rows,"kg_frescos":sumar("kg_frescos"),"importe":sumar("importe"),
            "pagos_registrados":sumar("pagos_registrados"),"por_cobrar":sumar("por_cobrar")}


@router.get("/liquidaciones")
def liquidaciones(db: Session=Depends(get_db),actor=Depends(admin)):
    return filas_entregas(db)


@router.post("/historicas/{cosecha_id}/titular")
def verificar_titular(cosecha_id:int,data:Titular,db:Session=Depends(get_db),actor=Depends(admin)):
    MovimientoRepositoryImpl(db)._bloquear()
    c=db.get(CosechaDB,cosecha_id,with_for_update=True)
    if not c or c.borrador:
        raise HTTPException(404,"Entrega no encontrada.")
    f=db.get(FincaDB,c.finca_id,with_for_update=True)
    cosechero=db.get(CosecheroDB,c.cosechero_id)
    if (f.usuario_id!=data.agricultor_id or db.get(EntregaTitularDB,c.id) or
            (cosechero.usuario_id is not None and cosechero.usuario_id!=data.agricultor_id)):
        raise HTTPException(409,"Verifica la titularidad y la asignación actual de la finca.")
    db.add(EntregaTitularDB(cosecha_id=c.id, usuario_id=data.agricultor_id, importe_conocido=c.monto_bs>0,
                            pagos_verificados=False, registrado_por=actor.id))
    db.commit()
    return {"confirmado": True}


@router.post("/entregas/{cosecha_id}/importe")
def confirmar_importe(cosecha_id:int,data:Importe,db:Session=Depends(get_db),actor=Depends(admin)):
    MovimientoRepositoryImpl(db)._bloquear()
    t=db.get(EntregaTitularDB,cosecha_id,with_for_update=True)
    if not t or t.importe_conocido:
        raise HTTPException(409,"La entrega necesita un titular y un importe pendiente de confirmar.")
    c=db.get(CosechaDB,cosecha_id,with_for_update=True)
    c.monto_bs=data.importe_bs
    t.importe_conocido=True
    t.respaldo_importe=data.referencia
    t.conciliado_por=actor.id
    db.commit()
    return {"confirmado":True}


@router.post("/entregas/{cosecha_id}/pagos",status_code=201)
def pagar(cosecha_id:int,data:Abono,db:Session=Depends(get_db),actor=Depends(admin)):
    MovimientoRepositoryImpl(db)._bloquear()
    t=db.get(EntregaTitularDB,cosecha_id, with_for_update=True)
    if not t or not t.importe_conocido:
        raise HTTPException(409,"Confirma titular e importe antes de registrar el pago.")
    c=db.get(CosechaDB,cosecha_id)
    lote=db.query(LoteDB).filter_by(cosecha_id=c.id).first()
    fecha_valida(data.fecha,lote.fecha_ingreso if lote else c.fecha)
    pagado=db.query(func.sum(PagoAgricultorDB.monto_bs)).filter_by(cosecha_id=c.id).scalar() or Decimal(0)
    if pagado+data.monto_bs>c.monto_bs:
        raise HTTPException(409,"El pago excede el importe de la entrega.")
    db.add(PagoAgricultorDB(cosecha_id=c.id,registrado_por=actor.id,**data.model_dump()))
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409,"Ese comprobante ya se registró para la entrega.") from exc
    return {"registrado":True}


@router.post("/entregas/{cosecha_id}/conciliar")
def conciliar(cosecha_id:int,db:Session=Depends(get_db),actor=Depends(admin)):
    MovimientoRepositoryImpl(db)._bloquear()
    t=db.get(EntregaTitularDB,cosecha_id,with_for_update=True)
    if not t or not t.importe_conocido:
        raise HTTPException(409,"La entrega requiere titular e importe confirmados.")
    t.pagos_verificados=True
    t.conciliado_por=actor.id
    db.commit()
    return {"conciliado":True}


@router.get("/pagos")
def comprobantes_de_pago(db:Session=Depends(get_db),actor=Depends(admin)):
    return [dict(entrega=p.cosecha_id,fecha=p.fecha,referencia=p.referencia,monto_bs=p.monto_bs)
            for p in db.query(PagoAgricultorDB).order_by(PagoAgricultorDB.fecha.desc(),PagoAgricultorDB.id.desc())]


@router.get("/ejemplos/{rol}")
def ejemplos(rol: Literal["administrador", "operador", "agricultor", "direccion"],
             actor=Depends(require_roles("admin", "operador", "cliente", "jefe"))):
    perfil = {"admin": "administrador", "operador": "operador", "cliente": "agricultor", "jefe": "direccion"}[actor.rol]
    if rol != perfil:
        raise HTTPException(403, "Abre los ejemplos desde tu perfil.")
    return EJEMPLOS_KARDEX
