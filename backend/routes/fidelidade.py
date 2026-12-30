from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Integer, String
from auth import get_db, somente_admin
from database import Base
from models import Cliente, Pedido

router = APIRouter(prefix="/fidelidade")
admin = [Depends(somente_admin)]

class Regra(Base):
    __tablename__ = "fidelidade_regra"
    id = Column(Integer, primary_key=True)
    ligada = Column(Boolean, default=False)
    meta = Column(Integer, default=10)
    premio = Column(String(100), default="1 a?a? gr?tis")

class Resgate(Base):
    __tablename__ = "fidelidade_resgates"
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, nullable=False)

class Dados(BaseModel):
    ligada: bool
    meta: int = Field(ge=2, le=100)
    premio: str = Field(min_length=2, max_length=100)

def regra_atual(db):
    return db.get(Regra, 1) or Regra(id=1, ligada=False, meta=10, premio="1 a?a? gr?tis")

def saldo(db, cliente_id, meta):
    entregues = db.query(Pedido).filter_by(cliente_id=cliente_id, status="entregue").count()
    usados = db.query(Resgate).filter_by(cliente_id=cliente_id).count()
    return max(entregues // meta - usados, 0), entregues % meta

@router.get("/regra", dependencies=admin)
def ver(db=Depends(get_db)):
    r = regra_atual(db)
    return {"ligada": r.ligada, "meta": r.meta, "premio": r.premio}

@router.put("/regra", dependencies=admin)
def salvar(d: Dados, db=Depends(get_db)):
    db.merge(Regra(id=1, **d.model_dump()))
    db.commit()
    return {"ok": True}

@router.get("/premios", dependencies=admin)
def premios(db=Depends(get_db)):
    meta = regra_atual(db).meta
    lista = []
    for c in db.query(Cliente):
        disponiveis, _ = saldo(db, c.id, meta)
        if disponiveis:
            lista.append({"id": c.id, "nome": c.nome, "telefone": c.telefone,
                          "disponiveis": disponiveis})
    return lista

@router.post("/resgatar/{cliente_id}", dependencies=admin)
def resgatar(cliente_id: int, db=Depends(get_db)):
    if not saldo(db, cliente_id, regra_atual(db).meta)[0]:
        raise HTTPException(400, "Cliente sem pr?mio dispon?vel")
    db.add(Resgate(cliente_id=cliente_id))
    db.commit()
    return {"ok": True}

@router.get("/pedido/{token}")
def do_cliente(token: str, db=Depends(get_db)):
    r = regra_atual(db)
    p = db.query(Pedido).filter_by(token_acompanhamento=token).first()
    if not r.ligada or not p:
        return {"ligada": False}
    disponiveis, progresso = saldo(db, p.cliente_id, r.meta)
    return {"ligada": True, "meta": r.meta, "premio": r.premio,
            "progresso": progresso, "disponiveis": disponiveis}