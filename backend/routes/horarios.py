from datetime import datetime, time, timedelta, timezone
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, Integer, String
from auth import get_db, somente_admin
from database import Base

router = APIRouter()
BRASILIA = timezone(timedelta(hours=-3))
HORA = r"^([01]\d|2[0-3]):[0-5]\d$"

class Horario(Base):
    __tablename__ = "horarios"
    dia = Column(Integer, primary_key=True)  # 0 = segunda
    abre = Column(String(5))
    fecha = Column(String(5))

class Agenda(Base):
    __tablename__ = "agenda"
    id = Column(Integer, primary_key=True)
    antecedencia = Column(Integer, default=60)
    dias = Column(Integer, default=7)

class Agendamento(Base):
    __tablename__ = "agendamentos"
    pedido_id = Column(Integer, primary_key=True)
    quando = Column(DateTime, nullable=False)

class Dia(BaseModel):
    dia: int = Field(ge=0, le=6)
    abre: str = Field(pattern=HORA)
    fecha: str = Field(pattern=HORA)

class Dados(BaseModel):
    antecedencia: int = Field(ge=0, le=1440)
    dias: int = Field(ge=0, le=30)
    horarios: list[Dia]

def opcoes(db):
    cfg = db.get(Agenda, 1) or Agenda(antecedencia=60, dias=7)
    agora = datetime.now(BRASILIA).replace(tzinfo=None)
    minimo = agora + timedelta(minutes=cfg.antecedencia)
    lista = []
    for d in range(-1, cfg.dias + 1):
        data = agora.date() + timedelta(days=d)
        h = db.get(Horario, data.weekday())
        if not h:
            continue
        t = datetime.combine(data, time.fromisoformat(h.abre))
        fim = datetime.combine(data, time.fromisoformat(h.fecha))
        if fim <= t:  # fecha depois da meia-noite
            fim += timedelta(days=1)
        while t <= fim:
            if t >= minimo:
                lista.append(t.isoformat(timespec="minutes"))
            t += timedelta(minutes=30)
    return lista

@router.get("/horarios/opcoes")
def listar_opcoes(db=Depends(get_db)):
    return opcoes(db)

@router.get("/horarios")
def ver(db=Depends(get_db)):
    cfg = db.get(Agenda, 1) or Agenda(antecedencia=60, dias=7)
    return {"antecedencia": cfg.antecedencia, "dias": cfg.dias,
            "horarios": db.query(Horario).all()}

@router.put("/horarios", dependencies=[Depends(somente_admin)])
def salvar(d: Dados, db=Depends(get_db)):
    db.merge(Agenda(id=1, antecedencia=d.antecedencia, dias=d.dias))
    db.query(Horario).delete()
    for h in d.horarios:
        db.add(Horario(**h.model_dump()))
    db.commit()
    return {"ok": True}
