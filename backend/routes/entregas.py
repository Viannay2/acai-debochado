from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth import get_db, somente_loja
from models import Cliente, ItemPedido, Mensagem, Pedido, Usuario
from routes.horarios import Agendamento

router = APIRouter(prefix="/painel", dependencies=[Depends(somente_loja)])
FECHADOS = ("entregue", "cancelado")

class Mudanca(BaseModel):
    status: Literal["confirmado", "montando", "pronto", "cancelado", "em_entrega"]
    entregador_id: int | None = None

@router.get("/pedidos")
def listar(db=Depends(get_db)):
    consulta = db.query(Pedido).order_by(Pedido.id.desc())
    abertos = consulta.filter(Pedido.status.not_in(FECHADOS)).all()
    fechados = consulta.filter(Pedido.status.in_(FECHADOS)).limit(50).all()
    saida = []
    for p in abertos + fechados:
        c = db.get(Cliente, p.cliente_id)
        a = db.get(Agendamento, p.id)
        itens = db.query(ItemPedido).filter_by(pedido_id=p.id).all()
        total = p.taxa_entrega + sum(i.preco_unitario * i.quantidade for i in itens)
        saida.append({
            "id": p.id, "codigo": p.codigo, "status": p.status,
            "agendado": a.quando.isoformat() if a else None,
            "cliente": c.nome, "telefone": c.telefone,
            "endereco": f"{p.endereco} - {p.bairro}",
            "pagamento": p.forma_pagamento, "observacao": p.observacao,
            "entregador_id": p.entregador_id, "total": float(total),
            "gorjeta": float(p.gorjeta or 0),
            "pagamento_status": p.pagamento_status,
            "gorjeta_status": p.gorjeta_status or "sem",
            "cliente_id": p.cliente_id,
            "mensagens_nao_lidas": db.query(Mensagem).filter_by(
                cliente_id=p.cliente_id, autor="cliente", lida_loja=False).count(),
            "itens": [f"{i.quantidade}x {i.nome_produto}" +
                      (f" — {i.detalhes}" if i.detalhes else "") for i in itens]})
    return saida

@router.put("/pedidos/{id}")
def mudar(id: int, d: Mudanca, db=Depends(get_db)):
    p = db.get(Pedido, id)
    if not p or p.status in FECHADOS:
        raise HTTPException(400, "Pedido não pode ser alterado")
    if d.status == "em_entrega":
        u = db.get(Usuario, d.entregador_id or 0)
        if not u or u.papel != "entregador" or not u.ativo:
            raise HTTPException(400, "Escolha um entregador")
        p.entregador_id = u.id
    p.status = d.status
    db.commit()
    return {"ok": True}


@router.put("/pedidos/{id}/confirmar-pagamento")
def confirmar_pagamento(id: int, db=Depends(get_db)):
    """Loja/atendente confirma que o Pix caiu (conferido no banco)."""
    p = db.get(Pedido, id)
    if not p:
        raise HTTPException(404, "Pedido não encontrado")
    if p.pagamento_status in ("aguardando_pix", "cliente_diz_pago"):
        p.pagamento_status = "confirmado"
    if p.gorjeta_status in ("aguardando_pix", "cliente_diz_pago"):
        p.gorjeta_status = "confirmado"
    db.commit()
    return {"ok": True, "pagamento_status": p.pagamento_status,
            "gorjeta_status": p.gorjeta_status}
