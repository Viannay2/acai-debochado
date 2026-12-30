from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import gerar_hash, get_db, somente_admin
from models import Usuario

router = APIRouter(prefix="/entregadores", dependencies=[Depends(somente_admin)])

class Novo(BaseModel):
    nome: str = Field(min_length=2, max_length=100)
    login: str = Field(min_length=3, max_length=50)
    senha: str = Field(min_length=6)

@router.get("")
def listar(db=Depends(get_db)):
    lista = db.query(Usuario).filter_by(papel="entregador", ativo=True).all()
    return [{"id": u.id, "nome": u.nome} for u in lista]

@router.post("")
def criar(d: Novo, db=Depends(get_db)):
    if db.query(Usuario).filter_by(login=d.login).first():
        raise HTTPException(400, "Login já existe")
    db.add(Usuario(nome=d.nome, login=d.login,
                   senha_hash=gerar_hash(d.senha), papel="entregador"))
    db.commit()
    return {"ok": True}