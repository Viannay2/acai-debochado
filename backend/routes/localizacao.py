from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db, somente_admin, usuario_atual
from models import Cliente, ItemPedido, Pedido, Usuario, agora

router = APIRouter()

class Posicao(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

@router.get("/minhas-entregas")
def minhas(u=Depends(usuario_atual), db=Depends(get_db)):
    saida = []
    for p in db.query(Pedido).filter_by(entregador_id=u.id, status="em_entrega"):
        c = db.get(Cliente, p.cliente_id)
        itens = db.query(ItemPedido).filter_by(pedido_id=p.id).all()
        total = p.taxa_entrega + sum(i.preco_unitario * i.quantidade for i in itens)
        saida.append({"id": p.id, "codigo": p.codigo, "cliente": c.nome,
            "telefone": c.telefone, "endereco": f"{p.endereco}, {p.bairro}",
            "pagamento": p.forma_pagamento, "observacao": p.observacao,
            "total": float(total),
            "itens": [f"{i.quantidade}x {i.nome_produto} {i.complementos}" for i in itens]})
    return saida

@router.put("/minhas-entregas/{id}/finalizar")
def finalizar(id: int, u=Depends(usuario_atual), db=Depends(get_db)):
    p = db.get(Pedido, id)
    if not p or p.entregador_id != u.id or p.status != "em_entrega":
        raise HTTPException(404, "Entrega não encontrada")
    p.status, p.entregue_em = "entregue", agora()
    db.commit()
    return {"ok": True}

@router.put("/localizacao")
def atualizar(d: Posicao, u=Depends(usuario_atual), db=Depends(get_db)):
    u.latitude, u.longitude, u.localizado_em = d.latitude, d.longitude, agora()
    db.merge(u)
    db.commit()
    return {"ok": True}

@router.delete("/localizacao")
def encerrar(u=Depends(usuario_atual), db=Depends(get_db)):
    u.latitude = u.longitude = u.localizado_em = None
    db.merge(u)
    db.commit()
    return {"ok": True}

@router.get("/localizacoes", dependencies=[Depends(somente_admin)])
def todas(db=Depends(get_db)):
    lista = db.query(Usuario).filter(Usuario.latitude.is_not(None))
    return [{"nome": u.nome, "latitude": u.latitude, "longitude": u.longitude,
             "quando": u.localizado_em.replace(tzinfo=timezone.utc)} for u in lista]
