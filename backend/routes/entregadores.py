from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import gerar_hash, get_db, somente_admin, somente_loja
from models import Usuario

router = APIRouter(prefix="/entregadores")

class Novo(BaseModel):
    nome: str = Field(min_length=2, max_length=100)
    login: str = Field(min_length=3, max_length=50)
    senha: str = Field(min_length=6)

@router.get("", dependencies=[Depends(somente_loja)])
def listar(db=Depends(get_db)):
    lista = db.query(Usuario).filter_by(papel="entregador", ativo=True).all()
    return [{"id": u.id, "nome": u.nome} for u in lista]

@router.post("", dependencies=[Depends(somente_admin)])
def criar(d: Novo, db=Depends(get_db)):
    if db.query(Usuario).filter_by(login=d.login).first():
        raise HTTPException(400, "Login já existe")
    db.add(Usuario(nome=d.nome, login=d.login,
                   senha_hash=gerar_hash(d.senha), papel="entregador"))
    db.commit()
    return {"ok": True}
class NovoUsuario(Novo):
    papel: str = "atendente"

@router.post("/usuarios", dependencies=[Depends(somente_admin)])
def criar_usuario(d: NovoUsuario, db=Depends(get_db)):
    if d.papel not in ("atendente", "entregador"):
        raise HTTPException(400, "Papel inválido")
    if db.query(Usuario).filter_by(login=d.login).first():
        raise HTTPException(400, "Login já existe")
    db.add(Usuario(nome=d.nome, login=d.login,
                   senha_hash=gerar_hash(d.senha), papel=d.papel))
    db.commit()
    return {"ok": True}


@router.get("/usuarios", dependencies=[Depends(somente_admin)])
def listar_usuarios(db=Depends(get_db)):
    lista = (db.query(Usuario)
             .filter(Usuario.papel.in_(("atendente", "entregador")),
                     Usuario.ativo.is_(True)).all())
    return [{"id": u.id, "nome": u.nome, "login": u.login,
             "papel": u.papel} for u in lista]

@router.delete("/usuarios/{id}", dependencies=[Depends(somente_admin)])
def desativar_usuario(id: int, db=Depends(get_db)):
    u = db.get(Usuario, id)
    if not u or u.papel not in ("atendente", "entregador"):
        raise HTTPException(404, "Usuário não encontrado")
    u.ativo = False
    u.latitude = u.longitude = None
    db.commit()
    return {"ok": True}
