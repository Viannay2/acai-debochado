from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db, somente_loja, usuario_atual
from models import Cliente, ItemPedido, Mensagem, Pedido, Usuario, agora
from routes.recursos import ligada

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
            "gorjeta": float(p.gorjeta or 0),
            "gorjeta_status": p.gorjeta_status or "sem",
            "pagamento_status": p.pagamento_status,
            "cliente_id": p.cliente_id,
            "itens": [f"{i.quantidade}x {i.nome_produto}" +
                      (f" — {i.detalhes}" if i.detalhes else "") for i in itens]})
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

@router.get("/localizacoes", dependencies=[Depends(somente_loja)])
def todas(db=Depends(get_db)):
    lista = db.query(Usuario).filter(Usuario.latitude.is_not(None))
    return [{"nome": u.nome, "latitude": u.latitude, "longitude": u.longitude,
             "quando": u.localizado_em.replace(tzinfo=timezone.utc)} for u in lista]


class TextoMotoboy(BaseModel):
    texto: str = Field(min_length=1, max_length=500)

def _entrega_do_motoboy(db, u, id):
    p = db.get(Pedido, id)
    if not p or p.entregador_id != u.id:
        raise HTTPException(404, "Entrega não encontrada")
    return p

@router.get("/minhas-entregas/{id}/mensagens")
def mensagens_entrega(id: int, u=Depends(usuario_atual), db=Depends(get_db)):
    if not ligada(db, "conversa"):
        raise HTTPException(403, "Conversa está desligada pela loja")
    p = _entrega_do_motoboy(db, u, id)
    lista = (db.query(Mensagem).filter_by(cliente_id=p.cliente_id)
             .order_by(Mensagem.id).limit(200).all())
    return [{"autor": m.autor, "texto": m.texto} for m in lista]

@router.post("/minhas-entregas/{id}/mensagens")
def responder_entrega(id: int, d: TextoMotoboy, u=Depends(usuario_atual),
                      db=Depends(get_db)):
    if not ligada(db, "conversa"):
        raise HTTPException(403, "Conversa está desligada pela loja")
    p = _entrega_do_motoboy(db, u, id)
    db.add(Mensagem(cliente_id=p.cliente_id, pedido_id=p.id,
                    autor="motoboy", texto=d.texto.strip()))
    db.commit()
    return {"ok": True}
