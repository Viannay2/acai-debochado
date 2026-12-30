import secrets
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db
from models import *
from routes.horarios import Agendamento, opcoes
from routes.recursos import ligada

router = APIRouter(prefix="/pedidos")

class Item(BaseModel):
    produto_id: int
    complementos: list[int] = []
    quantidade: int = Field(ge=1, le=50)

class NovoPedido(BaseModel):
    nome: str = Field(min_length=2, max_length=100)
    telefone: str = Field(pattern=r"^\d{10,11}$")
    endereco: str = Field(min_length=5, max_length=250)
    bairro_id: int
    forma_pagamento: Literal["dinheiro", "pix", "cartao"]
    observacao: str = Field("", max_length=300)
    agendado_para: str | None = None
    itens: list[Item] = Field(min_length=1)

@router.post("")
def criar(d: NovoPedido, db=Depends(get_db)):
    loja = db.query(Configuracao).first()
    if not loja:
        raise HTTPException(400, "A loja ainda não foi configurada")
    quando, obs = None, d.observacao
    if d.agendado_para:
        if not ligada(db, "agendamento") or d.agendado_para not in opcoes(db):
            raise HTTPException(400, "Horário indisponível")
        quando = datetime.fromisoformat(d.agendado_para)
        obs = f"⏰ AGENDADO {quando:%d/%m às %H:%M}. {obs}"[:300]
    elif not loja.aberta:
        raise HTTPException(400, "A loja está fechada")
    bairro = db.get(Bairro, d.bairro_id)
    if not bairro:
        raise HTTPException(400, "Bairro não atendido")

    cliente = db.query(Cliente).filter_by(telefone=d.telefone).first()
    if not cliente:
        cliente = Cliente(nome=d.nome, telefone=d.telefone)
        db.add(cliente)
        db.flush()

    pedido = Pedido(codigo=secrets.token_hex(3).upper(),
                    token_acompanhamento=secrets.token_urlsafe(24),
                    cliente_id=cliente.id, endereco=d.endereco,
                    bairro=bairro.nome, taxa_entrega=bairro.taxa,
                    forma_pagamento=d.forma_pagamento, observacao=obs)
    db.add(pedido)
    db.flush()
    if quando:
        db.add(Agendamento(pedido_id=pedido.id, quando=quando))

    total = bairro.taxa
    for item in d.itens:
        p = db.get(Produto, item.produto_id)
        if not p or not p.ativo:
            raise HTTPException(400, "Produto indisponível")
        comps = [db.get(Complemento, i) for i in set(item.complementos)]
        if any(c is None or c.produto_id != p.id for c in comps):
            raise HTTPException(400, "Complemento inválido")
        preco = p.preco + sum(c.preco for c in comps)
        total += preco * item.quantidade
        db.add(ItemPedido(pedido_id=pedido.id, nome_produto=p.nome,
                          complementos=", ".join(c.nome for c in comps)[:300],
                          quantidade=item.quantidade, preco_unitario=preco))
    db.commit()
    return {"codigo": pedido.codigo, "token": pedido.token_acompanhamento,
            "total": float(total), "whatsapp": loja.whatsapp}

@router.get("/acompanhar/{token}")
def acompanhar(token: str, db=Depends(get_db)):
    p = db.query(Pedido).filter_by(token_acompanhamento=token).first()
    if not p:
        raise HTTPException(404, "Pedido não encontrado")
    return {"codigo": p.codigo, "status": p.status}
