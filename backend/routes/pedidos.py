import secrets
from datetime import datetime
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db
from models import *
from routes.clientes import gerar_codigo, token_cliente
from routes.horarios import Agendamento, opcoes
from routes.recursos import ligada

router = APIRouter(prefix="/pedidos")

class Item(BaseModel):
    produto_id: int
    complementos: list[int] = []
    excluidos: list[int] = []  # ingredientes tirados do hambúrguer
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

def _nomes(comps):
    return ", ".join(c.nome for c in comps)

def montar_item(db, loja, item):
    """Valida a montagem e calcula preço/detalhes no servidor.

    Açaí: acompanhamentos no meio/em cima, calda escolha única;
    a loja configura quantos itens vão grátis e o preço do extra.
    Hambúrguer: vem completo; cliente tira ingrediente e soma extra.
    """
    p = db.get(Produto, item.produto_id)
    if not p or not p.ativo:
        raise HTTPException(400, "Produto indisponível")
    comps = [db.get(Complemento, i) for i in dict.fromkeys(item.complementos)]
    excluidos = [db.get(Complemento, i) for i in dict.fromkeys(item.excluidos)]
    if any(c is None or c.produto_id != p.id for c in comps + excluidos):
        raise HTTPException(400, "Complemento inválido")
    tipo = p.tipo or "simples"
    preco = Decimal(p.preco)
    partes = []

    if tipo == "acai":
        caldas = [c for c in comps if c.grupo == "calda"]
        if len(caldas) > 1:
            raise HTTPException(400, "Escolha só uma calda")
        meio = [c for c in comps if c.grupo == "meio"]
        cima = [c for c in comps if c.grupo in ("cima", "acompanhamento")]
        outros = [c for c in comps if c not in meio + cima + caldas]
        acompanhamentos = meio + cima
        gratis = p.itens_gratis if p.itens_gratis is not None else loja.itens_gratis
        if gratis is None:
            gratis = 5
        preco_extra = p.preco_extra if p.preco_extra is not None else loja.preco_extra
        if preco_extra is None:
            preco_extra = Decimal(2)
        extras = 0 if gratis < 0 else max(len(acompanhamentos) - gratis, 0)
        preco += Decimal(preco_extra) * extras
        preco += sum((Decimal(c.preco) for c in caldas + outros), Decimal(0))
        if meio:
            partes.append("No meio: " + _nomes(meio))
        if cima:
            partes.append("Em cima: " + _nomes(cima))
        partes.append("Calda: " + (_nomes(caldas) if caldas else "sem calda"))
        if outros:
            partes.append(_nomes(outros))
        if extras:
            partes.append(f"({extras} item(ns) extra(s))")
    elif tipo == "hamburguer":
        ingredientes = [c for c in excluidos if c.grupo == "ingrediente"]
        if len(ingredientes) != len(excluidos):
            raise HTTPException(400, "Só dá para tirar ingrediente do hambúrguer")
        extras = [c for c in comps if c.grupo == "extra"]
        outros = [c for c in comps if c.grupo not in ("extra", "ingrediente")]
        preco += sum((Decimal(c.preco) for c in extras + outros), Decimal(0))
        if ingredientes:
            partes.append("Sem: " + _nomes(ingredientes))
        else:
            partes.append("Completo")
        if extras:
            partes.append("Extra: " + _nomes(extras))
        if outros:
            partes.append(_nomes(outros))
    else:
        preco += sum((Decimal(c.preco) for c in comps), Decimal(0))
        if comps:
            partes.append(_nomes(comps))
        if excluidos:
            partes.append("Sem: " + _nomes(excluidos))

    detalhes = " | ".join(partes)[:600]
    return p, preco, detalhes, comps, excluidos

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

    # Valida/preça tudo antes de gravar qualquer coisa
    montados = [(item, *montar_item(db, loja, item)) for item in d.itens]

    cliente = db.query(Cliente).filter_by(telefone=d.telefone).first()
    codigo_acesso = None
    if not cliente:
        cliente = Cliente(nome=d.nome, telefone=d.telefone)
        db.add(cliente)
        db.flush()
    cliente.nome = d.nome
    if not cliente.codigo_hash:
        # 1º pedido: gera o código de acesso ao histórico (mostrado 1 vez)
        codigo_acesso = gerar_codigo(db, cliente)

    # Guarda o endereço p/ próxima vez (sem duplicar)
    ja_tem = db.query(EnderecoCliente).filter_by(
        cliente_id=cliente.id, endereco=d.endereco).first()
    if not ja_tem:
        db.add(EnderecoCliente(cliente_id=cliente.id, rotulo="Casa",
                               endereco=d.endereco, bairro_id=bairro.id,
                               bairro=bairro.nome))

    pedido = Pedido(codigo=secrets.token_hex(3).upper(),
                    token_acompanhamento=secrets.token_urlsafe(24),
                    cliente_id=cliente.id, endereco=d.endereco,
                    bairro=bairro.nome, taxa_entrega=bairro.taxa,
                    forma_pagamento=d.forma_pagamento, observacao=obs)
    db.add(pedido)
    db.flush()
    if quando:
        db.add(Agendamento(pedido_id=pedido.id, quando=quando))

    total = Decimal(bairro.taxa)
    for item, p, preco, detalhes, comps, excluidos in montados:
        total += preco * item.quantidade
        db.add(ItemPedido(
            pedido_id=pedido.id, nome_produto=p.nome,
            complementos=detalhes, detalhes=detalhes,
            produto_id=p.id,
            complementos_ids=",".join(str(c.id) for c in comps),
            excluidos_ids=",".join(str(c.id) for c in excluidos),
            quantidade=item.quantidade, preco_unitario=preco))
    db.commit()
    resposta = {"codigo": pedido.codigo, "token": pedido.token_acompanhamento,
                "total": float(total), "whatsapp": loja.whatsapp}
    if codigo_acesso:
        # Só no 1º pedido: quem já tem código entra com ele.
        # Devolver acesso a quem só digitou o número vazaria o histórico.
        resposta["codigo_acesso"] = codigo_acesso
        resposta["cliente_token"] = token_cliente(cliente)
    return resposta

@router.get("/acompanhar/{token}")
def acompanhar(token: str, db=Depends(get_db)):
    p = db.query(Pedido).filter_by(token_acompanhamento=token).first()
    if not p:
        raise HTTPException(404, "Pedido não encontrado")
    return {"codigo": p.codigo, "status": p.status, "id": p.id}
