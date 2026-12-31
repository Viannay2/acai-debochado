"""Conta do cliente: histórico, endereços, favorito e conversa.

A chave é o número de celular + código de acesso (gerado no 1º pedido).
Nunca liberamos dados só pelo número: sem o código, nada aparece.
Pedir nunca depende disso — o código só recupera histórico/endereços.
"""
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from auth import SECRET_KEY, gerar_hash, get_db, senha_correta, somente_loja
from routes.recursos import ligada
from models import (Bairro, Cliente, Complemento, EnderecoCliente, ItemPedido,
                    Mensagem, Pedido, Produto)

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def gerar_codigo(db, cliente):
    """Cria um código novo (o antigo para de valer) e devolve o código."""
    codigo = f"{secrets.randbelow(900000) + 100000}"
    cliente.codigo_hash = gerar_hash(codigo)
    db.commit()
    return codigo


def token_cliente(cliente):
    validade = datetime.now(timezone.utc) + timedelta(days=60)
    return jwt.encode({"sub": f"cliente:{cliente.id}", "exp": validade},
                      SECRET_KEY, algorithm="HS256")


def _exigir(db, nome, rotulo):
    if not ligada(db, nome):
        raise HTTPException(403, rotulo + " está desligado pela loja")

def cliente_atual(c: HTTPAuthorizationCredentials = Depends(bearer),
                  db=Depends(get_db)):
    _exigir(db, "conta_cliente", "Conta do cliente")
    if not c:
        raise HTTPException(401, "Entre com seu telefone e código")
    try:
        dados = jwt.decode(c.credentials, SECRET_KEY, algorithms=["HS256"])
        cliente_id = int(str(dados["sub"]).split(":")[1])
    except Exception:
        raise HTTPException(401, "Entre com seu telefone e código")
    cliente = db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(401, "Entre com seu telefone e código")
    return cliente


class Acesso(BaseModel):
    telefone: str = Field(pattern=r"^\d{10,11}$")
    codigo: str = Field(min_length=4, max_length=12)


def endereco_saida(e):
    return {"id": e.id, "rotulo": e.rotulo, "endereco": e.endereco,
            "bairro_id": e.bairro_id, "bairro": e.bairro}


def pedido_saida(db, p):
    itens = db.query(ItemPedido).filter_by(pedido_id=p.id).all()
    total = p.taxa_entrega + sum(i.preco_unitario * i.quantidade for i in itens)
    return {
        "id": p.id, "codigo": p.codigo, "status": p.status,
        "favorito": bool(p.favorito), "total": float(total),
        "criado_em": p.criado_em.isoformat() if p.criado_em else None,
        "endereco": p.endereco, "bairro": p.bairro,
        "itens": [{"nome": i.nome_produto, "quantidade": i.quantidade,
                   "detalhes": i.detalhes or i.complementos or "",
                   "preco": float(i.preco_unitario)} for i in itens],
    }


@router.post("/cliente/acesso")
def acessar(d: Acesso, db=Depends(get_db)):
    _exigir(db, "conta_cliente", "Conta do cliente")
    cliente = db.query(Cliente).filter_by(telefone=d.telefone).first()
    if (not cliente or not cliente.codigo_hash
            or not senha_correta(d.codigo, cliente.codigo_hash)):
        raise HTTPException(401, "Telefone ou código incorretos")
    return {"token": token_cliente(cliente), "nome": cliente.nome}


@router.get("/cliente/eu")
def eu(cliente=Depends(cliente_atual), db=Depends(get_db)):
    enderecos = db.query(EnderecoCliente).filter_by(cliente_id=cliente.id).all()
    pedidos = (db.query(Pedido).filter_by(cliente_id=cliente.id)
               .order_by(Pedido.id.desc()).limit(30).all())
    return {"nome": cliente.nome, "telefone": cliente.telefone,
            "enderecos": [endereco_saida(e) for e in enderecos],
            "pedidos": [pedido_saida(db, p) for p in pedidos]}


class NovoEndereco(BaseModel):
    rotulo: str = Field("Casa", max_length=40)
    endereco: str = Field(min_length=5, max_length=250)
    bairro_id: int


@router.post("/cliente/enderecos")
def criar_endereco(d: NovoEndereco, cliente=Depends(cliente_atual),
                   db=Depends(get_db)):
    bairro = db.get(Bairro, d.bairro_id)
    if not bairro:
        raise HTTPException(400, "Bairro não atendido")
    e = EnderecoCliente(cliente_id=cliente.id, rotulo=d.rotulo or "Casa",
                        endereco=d.endereco, bairro_id=bairro.id,
                        bairro=bairro.nome)
    db.add(e)
    db.commit()
    db.refresh(e)
    return endereco_saida(e)


@router.delete("/cliente/enderecos/{id}")
def apagar_endereco(id: int, cliente=Depends(cliente_atual),
                    db=Depends(get_db)):
    e = db.get(EnderecoCliente, id)
    if not e or e.cliente_id != cliente.id:
        raise HTTPException(404, "Endereço não encontrado")
    db.delete(e)
    db.commit()
    return {"ok": True}


def pedido_do_cliente(db, cliente, pedido_id):
    p = db.get(Pedido, pedido_id)
    if not p or p.cliente_id != cliente.id:
        raise HTTPException(404, "Pedido não encontrado")
    return p


@router.put("/cliente/pedidos/{id}/favorito")
def favoritar(id: int, cliente=Depends(cliente_atual), db=Depends(get_db)):
    _exigir(db, "repetir_pedido", "Repetir pedido/favorito")
    p = pedido_do_cliente(db, cliente, id)
    p.favorito = not p.favorito
    db.commit()
    return {"favorito": bool(p.favorito)}


@router.get("/cliente/repetir/{id}")
def repetir(id: int, cliente=Depends(cliente_atual), db=Depends(get_db)):
    """Devolve os itens do pedido p/ montar o carrinho de novo."""
    _exigir(db, "repetir_pedido", "Repetir pedido/favorito")
    p = pedido_do_cliente(db, cliente, id)
    saida = []
    for i in db.query(ItemPedido).filter_by(pedido_id=p.id):
        produto = db.get(Produto, i.produto_id or 0)
        if not produto or not produto.ativo \
                or (produto.canal or "ambos") == "presencial":
            continue

        def ids(texto):
            return [int(x) for x in (texto or "").split(",") if x.strip()]

        def validos(texto):
            resultado = []
            for cid in ids(texto):
                comp = db.get(Complemento, cid)
                if comp and comp.produto_id == produto.id:
                    resultado.append(cid)
            return resultado

        saida.append({"produto_id": produto.id, "nome": produto.nome,
                      "complementos": validos(i.complementos_ids),
                      "excluidos": validos(i.excluidos_ids),
                      "quantidade": i.quantidade})
    if not saida:
        raise HTTPException(400, "Itens desse pedido não estão mais no cardápio")
    return {"itens": saida}


# ---------------- conversa ----------------

class NovaMensagem(BaseModel):
    texto: str = Field(min_length=1, max_length=500)
    pedido_id: int | None = None


def mensagem_saida(m):
    return {"id": m.id, "autor": m.autor, "texto": m.texto,
            "pedido_id": m.pedido_id,
            "criado_em": m.criado_em.isoformat() if m.criado_em else None}


@router.get("/cliente/mensagens")
def minhas_mensagens(cliente=Depends(cliente_atual), db=Depends(get_db)):
    _exigir(db, "conversa", "Conversa com a loja")
    lista = (db.query(Mensagem).filter_by(cliente_id=cliente.id)
             .order_by(Mensagem.id).limit(200).all())
    return [mensagem_saida(m) for m in lista]


@router.post("/cliente/mensagens")
def enviar_mensagem(d: NovaMensagem, cliente=Depends(cliente_atual),
                    db=Depends(get_db)):
    _exigir(db, "conversa", "Conversa com a loja")
    pedido_id = None
    if d.pedido_id:
        pedido_id = pedido_do_cliente(db, cliente, d.pedido_id).id
    m = Mensagem(cliente_id=cliente.id, pedido_id=pedido_id,
                 autor="cliente", texto=d.texto.strip())
    db.add(m)
    db.commit()
    db.refresh(m)
    return mensagem_saida(m)


# ---------------- lado da loja (admin e atendente) ----------------

loja = [Depends(somente_loja)]


@router.get("/painel/clientes", dependencies=loja)
def buscar_cliente(telefone: str, db=Depends(get_db)):
    cliente = db.query(Cliente).filter_by(telefone=telefone).first()
    if not cliente:
        raise HTTPException(404, "Cliente não encontrado")
    return {"id": cliente.id, "nome": cliente.nome,
            "telefone": cliente.telefone}


@router.post("/painel/clientes/{id}/novo-codigo", dependencies=loja)
def novo_codigo(id: int, db=Depends(get_db)):
    """Loja gera código novo p/ mandar no WhatsApp da cliente.

    Só chega a quem está com o número; o código antigo para de valer.
    """
    _exigir(db, "conta_cliente", "Conta do cliente")
    cliente = db.get(Cliente, id)
    if not cliente:
        raise HTTPException(404, "Cliente não encontrado")
    return {"codigo": gerar_codigo(db, cliente),
            "nome": cliente.nome, "telefone": cliente.telefone}


@router.get("/painel/conversas/{cliente_id}", dependencies=loja)
def conversa(cliente_id: int, db=Depends(get_db)):
    _exigir(db, "conversa", "Conversa com a loja")
    lista = (db.query(Mensagem).filter_by(cliente_id=cliente_id)
             .order_by(Mensagem.id).limit(200).all())
    for m in lista:
        m.lida_loja = True
    db.commit()
    return [mensagem_saida(m) for m in lista]


class RespostaLoja(BaseModel):
    texto: str = Field(min_length=1, max_length=500)


@router.post("/painel/conversas/{cliente_id}", dependencies=loja)
def responder(cliente_id: int, d: RespostaLoja, db=Depends(get_db)):
    _exigir(db, "conversa", "Conversa com a loja")
    if not db.get(Cliente, cliente_id):
        raise HTTPException(404, "Cliente não encontrado")
    m = Mensagem(cliente_id=cliente_id, autor="loja", texto=d.texto.strip(),
                 lida_loja=True)
    db.add(m)
    db.commit()
    db.refresh(m)
    return mensagem_saida(m)
