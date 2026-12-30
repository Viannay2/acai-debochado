from datetime import date, timedelta
from typing import Literal, get_args
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Date, Integer, String
from auth import get_db, somente_admin
from database import Base
from routes.produtos import salvar_foto

router = APIRouter()
admin = [Depends(somente_admin)]
Nome = Literal["banners", "compartilhar", "aviso", "agendamento", "jogo", "whatsapp"]

class Chave(Base):
    __tablename__ = "chaves"
    nome = Column(String(30), primary_key=True)
    ligada = Column(Boolean, default=False)

class Banner(Base):
    __tablename__ = "banners"
    id = Column(Integer, primary_key=True)
    titulo = Column(String(100))
    foto_url = Column(String(300), nullable=False)
    ate = Column(Date)

class Placar(Base):
    __tablename__ = "placar"
    id = Column(Integer, primary_key=True)
    apelido = Column(String(20), nullable=False)
    pontos = Column(Integer, nullable=False)
    dia = Column(Date, default=date.today)

class Pontuacao(BaseModel):
    apelido: str = Field(min_length=2, max_length=20)
    pontos: int = Field(ge=1, le=100)

def ligada(db, nome):
    c = db.get(Chave, nome)
    return c.ligada if c else nome == "whatsapp"  # WhatsApp começa ligado

@router.get("/recursos")
def ver(db=Depends(get_db)):
    return {n: ligada(db, n) for n in get_args(Nome)}

@router.put("/recursos/{nome}", dependencies=admin)
def mudar(nome: Nome, valor: bool, db=Depends(get_db)):
    db.merge(Chave(nome=nome, ligada=valor))
    db.commit()
    return {"ok": True}

@router.get("/banners")
def publicos(db=Depends(get_db)):
    if not ligada(db, "banners"):
        return []
    return [b for b in db.query(Banner) if not b.ate or b.ate >= date.today()]

@router.get("/banners/todos", dependencies=admin)
def todos(db=Depends(get_db)):
    return db.query(Banner).all()

@router.post("/banners", dependencies=admin)
def criar(titulo: str = Form(""), ate: str = Form(""),
          foto: UploadFile = File(...), db=Depends(get_db)):
    validade = date.fromisoformat(ate) if ate else None
    db.add(Banner(titulo=titulo[:100], ate=validade, foto_url=salvar_foto(foto)))
    db.commit()
    return {"ok": True}

@router.delete("/banners/{id}", dependencies=admin)
def apagar(id: int, db=Depends(get_db)):
    db.query(Banner).filter_by(id=id).delete()
    db.commit()
    return {"ok": True}

@router.get("/placar")
def placar(db=Depends(get_db)):
    segunda = date.today() - timedelta(days=date.today().weekday())
    return (db.query(Placar).filter(Placar.dia >= segunda)
            .order_by(Placar.pontos.desc()).limit(10).all())

@router.post("/placar")
def pontuar(d: Pontuacao, db=Depends(get_db)):
    if not ligada(db, "jogo"):
        raise HTTPException(400, "Jogo desligado")
    db.add(Placar(**d.model_dump()))
    db.commit()
    return {"ok": True}
