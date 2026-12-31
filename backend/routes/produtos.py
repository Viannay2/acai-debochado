import secrets
from decimal import Decimal
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from armazenamento import guardar
from auth import get_db, somente_admin
from models import Categoria, Complemento, Produto

router = APIRouter(prefix="/produtos")
admin = [Depends(somente_admin)]
TIPOS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
LIMITE = 3 * 1024 * 1024

class DadosProduto(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    preco: Decimal = Field(ge=0)
    categoria_id: int
    descricao: str = Field("", max_length=300)
    ativo: bool = True
    tipo: str = "simples"  # simples, acai ou hamburguer
    canal: str = "ambos"  # delivery, presencial ou ambos
    itens_gratis: int | None = None  # vazio = regra da loja; -1 = ilimitado
    preco_extra: Decimal | None = None

class DadosComplemento(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    preco: Decimal = Field(0, ge=0)
    # acompanhamento, meio, cima, calda, ingrediente ou extra
    grupo: str = "acompanhamento"

def buscar(db, modelo, id):
    item = db.get(modelo, id)
    if not item:
        raise HTTPException(404, "Não encontrado")
    return item

def salvar(db, item):
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

def salvar_foto(foto):
    conteudo = foto.file.read(LIMITE + 1)
    if foto.content_type not in TIPOS or len(conteudo) > LIMITE:
        raise HTTPException(400, "Envie JPG, PNG ou WEBP de até 3 MB")
    nome = secrets.token_hex(12) + TIPOS[foto.content_type]
    return guardar(nome, conteudo, foto.content_type)

CANAIS = ("delivery", "presencial", "ambos")

def vende_no_canal(produto, canal):
    return (produto.canal or "ambos") in ("ambos", canal)

@router.get("")
def listar(db=Depends(get_db)):
    # Cardápio online do cliente: só delivery (vidro não vai na bag).
    # Delivery desligado em Recursos = cardápio online vazio.
    from routes.recursos import ligada
    if not ligada(db, "venda_delivery"):
        return []
    return [p for p in db.query(Produto).filter_by(ativo=True)
            .order_by(Produto.id) if vende_no_canal(p, "delivery")]

@router.get("/todos", dependencies=admin)
def listar_todos(db=Depends(get_db)):
    return db.query(Produto).order_by(Produto.id).all()

@router.post("", dependencies=admin)
def criar(nome: str = Form(..., max_length=100), preco: Decimal = Form(..., ge=0),
          categoria_id: int = Form(...), descricao: str = Form("", max_length=300),
          tipo: str = Form("simples"), canal: str = Form("ambos"),
          itens_gratis: int | None = Form(None),
          preco_extra: Decimal | None = Form(None),
          foto: UploadFile = File(...), db=Depends(get_db)):
    buscar(db, Categoria, categoria_id)
    if tipo not in ("simples", "acai", "hamburguer"):
        raise HTTPException(400, "Tipo inválido")
    if canal not in CANAIS:
        raise HTTPException(400, "Canal inválido")
    return salvar(db, Produto(nome=nome, preco=preco, categoria_id=categoria_id,
                              descricao=descricao, tipo=tipo, canal=canal,
                              itens_gratis=itens_gratis,
                              preco_extra=preco_extra,
                              foto_url=salvar_foto(foto)))

@router.put("/{id}", dependencies=admin)
def editar(id: int, dados: DadosProduto, db=Depends(get_db)):
    p = buscar(db, Produto, id)
    buscar(db, Categoria, dados.categoria_id)
    if dados.tipo not in ("simples", "acai", "hamburguer"):
        raise HTTPException(400, "Tipo inválido")
    if dados.canal not in CANAIS:
        raise HTTPException(400, "Canal inválido")
    for campo, valor in dados.model_dump().items():
        setattr(p, campo, valor)
    return salvar(db, p)

@router.put("/{id}/foto", dependencies=admin)
def trocar_foto(id: int, foto: UploadFile = File(...), db=Depends(get_db)):
    p = buscar(db, Produto, id)
    p.foto_url = salvar_foto(foto)
    return salvar(db, p)

@router.get("/{id}/complementos")
def listar_complementos(id: int, db=Depends(get_db)):
    return db.query(Complemento).filter_by(produto_id=id).order_by(Complemento.id).all()

@router.post("/{id}/complementos", dependencies=admin)
def criar_complemento(id: int, dados: DadosComplemento, db=Depends(get_db)):
    buscar(db, Produto, id)
    if dados.grupo not in ("acompanhamento", "meio", "cima", "calda",
                           "ingrediente", "extra"):
        raise HTTPException(400, "Grupo inválido")
    return salvar(db, Complemento(produto_id=id, **dados.model_dump()))

@router.delete("/complementos/{id}", dependencies=admin)
def apagar_complemento(id: int, db=Depends(get_db)):
    db.delete(buscar(db, Complemento, id))
    db.commit()
    return {"ok": True}
