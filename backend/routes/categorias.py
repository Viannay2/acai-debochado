from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db, somente_admin
from models import Categoria, Produto

router = APIRouter(prefix="/categorias")
admin = [Depends(somente_admin)]

class Dados(BaseModel):
    nome: str = Field(min_length=1, max_length=60)

def buscar(db, id):
    c = db.get(Categoria, id)
    if not c:
        raise HTTPException(404, "Categoria não encontrada")
    return c

@router.get("")
def listar(db=Depends(get_db)):
    return db.query(Categoria).order_by(Categoria.nome).all()

@router.post("", dependencies=admin)
def criar(d: Dados, db=Depends(get_db)):
    db.add(Categoria(nome=d.nome))
    db.commit()
    return {"ok": True}

@router.put("/{id}", dependencies=admin)
def renomear(id: int, d: Dados, db=Depends(get_db)):
    buscar(db, id).nome = d.nome
    db.commit()
    return {"ok": True}

@router.delete("/{id}", dependencies=admin)
def apagar(id: int, db=Depends(get_db)):
    c = buscar(db, id)
    if db.query(Produto).filter_by(categoria_id=id).first():
        raise HTTPException(400, "Mova os produtos para outra categoria antes")
    db.delete(c)
    db.commit()
    return {"ok": True}