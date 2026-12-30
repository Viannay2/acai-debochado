from decimal import Decimal
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field
from auth import get_db, somente_admin
from models import Bairro, Configuracao, Usuario
from routes.produtos import salvar_foto

router = APIRouter(tags=["Configurações"])
admin = [Depends(somente_admin)]

class Loja(BaseModel):
    nome_loja: str = Field(min_length=2, max_length=100)
    whatsapp: str = Field(pattern=r"^\d{10,11}$")
    aberta: bool

class NovoBairro(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    taxa: Decimal = Field(ge=0)

def obter_loja(db):
    loja = db.query(Configuracao).first()
    if not loja:
        loja = Configuracao()
        db.add(loja)
    return loja

@router.get("/loja", dependencies=admin)
def ver_loja(db=Depends(get_db)):
    return db.query(Configuracao).first()

@router.put("/loja", dependencies=admin)
def salvar_loja(dados: Loja, db=Depends(get_db)):
    loja = obter_loja(db)
    for campo, valor in dados.model_dump().items():
        setattr(loja, campo, valor)
    db.commit()
    return {"ok": True}

@router.get("/loja/publica")
def publica(db=Depends(get_db)):
    loja = db.query(Configuracao).first()
    if not loja:
        return {"nome": "Minha Loja", "logo": None, "aberta": False}
    return {"nome": loja.nome_loja, "logo": loja.logo_url, "aberta": loja.aberta}

@router.put("/loja/logo", dependencies=admin)
def enviar_logo(foto: UploadFile = File(...), db=Depends(get_db)):
    obter_loja(db).logo_url = salvar_foto(foto)
    db.commit()
    return {"ok": True}

@router.get("/bairros")
def listar_bairros(db=Depends(get_db)):
    return db.query(Bairro).order_by(Bairro.nome).all()

@router.post("/bairros", dependencies=admin)
def criar_bairro(dados: NovoBairro, db=Depends(get_db)):
    db.add(Bairro(**dados.model_dump()))
    db.commit()
    return {"ok": True}

@router.delete("/bairros/{id}", dependencies=admin)
def apagar_bairro(id: int, db=Depends(get_db)):
    db.query(Bairro).filter_by(id=id).delete()
    db.commit()
    return {"ok": True}

@router.delete("/entregadores/{id}", dependencies=admin)
def desativar_entregador(id: int, db=Depends(get_db)):
    db.query(Usuario).filter_by(id=id, papel="entregador").update(
        {"ativo": False, "latitude": None, "longitude": None})
    db.commit()
    return {"ok": True}
