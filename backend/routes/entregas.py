from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db, somente_admin, somente_loja
from models import (Cliente, Configuracao, ItemPedido, Mensagem, Pedido,
                    Produto, RegistroOperacao, Usuario)
from routes.horarios import Agendamento
from routes.recursos import Banner

router = APIRouter(prefix="/painel", dependencies=[Depends(somente_loja)])
FECHADOS = ("entregue", "cancelado")
FUSO = ZoneInfo("America/Sao_Paulo")

class Mudanca(BaseModel):
    status: Literal["confirmado", "montando", "pronto", "cancelado", "em_entrega"]
    entregador_id: int | None = None

def _total(db, p):
    itens = db.query(ItemPedido).filter_by(pedido_id=p.id).all()
    return itens, float(p.taxa_entrega
                        + sum(i.preco_unitario * i.quantidade for i in itens))

def _cartao(db, p):
    c = db.get(Cliente, p.cliente_id)
    a = db.get(Agendamento, p.id)
    itens, total = _total(db, p)
    criado = p.criado_em
    if criado is not None and criado.tzinfo is None:
        criado = criado.replace(tzinfo=timezone.utc)
    return {
        "id": p.id, "codigo": p.codigo, "status": p.status,
        "criado_em": criado.isoformat() if criado else None,
        "agendado": a.quando.isoformat() if a else None,
        "cliente": c.nome, "telefone": c.telefone,
        "endereco": f"{p.endereco} - {p.bairro}",
        "pagamento": p.forma_pagamento, "observacao": p.observacao,
        "entregador_id": p.entregador_id, "total": total,
        "gorjeta": float(p.gorjeta or 0),
        "pagamento_status": p.pagamento_status,
        "gorjeta_status": p.gorjeta_status or "sem",
        "cliente_id": p.cliente_id,
        "mensagens_nao_lidas": db.query(Mensagem).filter_by(
            cliente_id=p.cliente_id, autor="cliente", lida_loja=False).count(),
        "itens": [f"{i.quantidade}x {i.nome_produto}" +
                  (f" — {i.detalhes}" if i.detalhes else "") for i in itens]}

@router.get("/pedidos")
def listar(db=Depends(get_db)):
    """Só pedidos em andamento (dashboard). Fechados vão p/ histórico."""
    abertos = (db.query(Pedido).filter(Pedido.status.not_in(FECHADOS))
               .order_by(Pedido.id).all())
    return [_cartao(db, p) for p in abertos]

@router.get("/pedidos/historico")
def historico(dia: str = "", busca: str = "", db=Depends(get_db)):
    """Entregues/cancelados, com filtro por dia e busca. Nada é apagado."""
    consulta = (db.query(Pedido).filter(Pedido.status.in_(FECHADOS))
                .order_by(Pedido.id.desc()))
    if dia:
        try:
            d = date.fromisoformat(dia)
        except ValueError:
            raise HTTPException(400, "Data inválida")
        inicio = datetime.combine(d, time.min, FUSO).astimezone(timezone.utc)
        fim = inicio + timedelta(days=1)
        consulta = consulta.filter(Pedido.criado_em >= inicio,
                                   Pedido.criado_em < fim)
    pedidos = consulta.limit(300).all()
    saida = [_cartao(db, p) for p in pedidos]
    termo = busca.strip().lower()
    if termo:
        saida = [c for c in saida if termo in c["cliente"].lower()
                 or termo in c["telefone"] or termo in c["codigo"].lower()]
    return saida[:100]

@router.get("/resumo-dia", dependencies=[Depends(somente_admin)])
def resumo_dia(db=Depends(get_db)):
    """Financeiro do dia — informação privilegiada, só administrador."""
    hoje = datetime.now(FUSO).date()
    inicio = datetime.combine(hoje, time.min, FUSO).astimezone(timezone.utc)
    pedidos = (db.query(Pedido).filter(Pedido.criado_em >= inicio,
                                       Pedido.criado_em < inicio + timedelta(days=1))
               .all())
    validos = [p for p in pedidos if p.status != "cancelado"]
    cancelados = [p for p in pedidos if p.status == "cancelado"]
    por_pagamento = {}
    total = 0.0
    for p in validos:
        _, valor = _total(db, p)
        total += valor
        por_pagamento[p.forma_pagamento] = round(
            por_pagamento.get(p.forma_pagamento, 0.0) + valor, 2)
    return {
        "dia": hoje.isoformat(),
        "pedidos": len(validos),
        "entregues": sum(p.status == "entregue" for p in validos),
        "em_andamento": sum(p.status not in FECHADOS for p in validos),
        "cancelados": len(cancelados),
        "total_vendido": round(total, 2),
        "ticket_medio": round(total / len(validos), 2) if validos else 0.0,
        "por_pagamento": por_pagamento,
        "gorjetas": round(sum(float(p.gorjeta or 0) for p in validos), 2),
    }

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

# --- Operação do turno (atendente pode, sem virar admin) ---
# Pausar item/promoção, pausar a loja e ajustar o tempo estimado.
# Tudo reversível e registrado. Preço, configurações, pagamentos,
# equipe, recursos e financeiro continuam só do administrador.

def _loja(db):
    loja = db.query(Configuracao).first()
    if not loja:
        loja = Configuracao()
        db.add(loja)
        db.flush()
    return loja

def _registrar(db, usuario, acao, detalhe):
    db.add(RegistroOperacao(usuario_id=usuario.id, usuario_nome=usuario.nome,
                            acao=acao, detalhe=(detalhe or "")[:200]))

@router.get("/operacao")
def operacao(db=Depends(get_db)):
    loja = _loja(db)
    return {
        "pausada": bool(loja.pausada),
        "aviso_pausa": loja.aviso_pausa or "",
        "tempo_estimado_min": loja.tempo_estimado_min or 40,
        # Sem preço: atendente opera o item, não mexe em valor.
        "produtos": [{"id": p.id, "nome": p.nome, "ativo": bool(p.ativo)}
                     for p in db.query(Produto).order_by(Produto.id)],
        "banners": [{"id": b.id, "titulo": b.titulo or f"Promoção {b.id}",
                     "pausado": bool(b.pausado)}
                    for b in db.query(Banner).order_by(Banner.id)],
    }

class Ativo(BaseModel):
    ativo: bool

@router.put("/operacao/produtos/{id}")
def pausar_produto(id: int, d: Ativo, db=Depends(get_db),
                   usuario=Depends(somente_loja)):
    p = db.get(Produto, id)
    if not p:
        raise HTTPException(404, "Produto não encontrado")
    p.ativo = d.ativo  # inativo some do cardápio do cliente na hora
    _registrar(db, usuario, "produto_ativo" if d.ativo else "produto_pausado",
               p.nome)
    db.commit()
    return {"ok": True, "ativo": bool(p.ativo)}

class Pausado(BaseModel):
    pausado: bool

@router.put("/operacao/banners/{id}")
def pausar_banner(id: int, d: Pausado, db=Depends(get_db),
                  usuario=Depends(somente_loja)):
    b = db.get(Banner, id)
    if not b:
        raise HTTPException(404, "Promoção não encontrada")
    b.pausado = d.pausado
    _registrar(db, usuario, "banner_pausado" if d.pausado else "banner_ativo",
               b.titulo or str(b.id))
    db.commit()
    return {"ok": True, "pausado": bool(b.pausado)}

class PausaLoja(BaseModel):
    pausada: bool
    aviso: str = Field("", max_length=200)

@router.put("/operacao/pausa")
def pausar_loja(d: PausaLoja, db=Depends(get_db),
                usuario=Depends(somente_loja)):
    loja = _loja(db)
    loja.pausada = d.pausada
    loja.aviso_pausa = d.aviso.strip() or None
    _registrar(db, usuario, "loja_pausada" if d.pausada else "loja_retomada",
               loja.aviso_pausa)
    db.commit()
    return {"ok": True, "pausada": bool(loja.pausada)}

class Tempo(BaseModel):
    minutos: int = Field(ge=5, le=180)

@router.put("/operacao/tempo")
def ajustar_tempo(d: Tempo, db=Depends(get_db),
                  usuario=Depends(somente_loja)):
    loja = _loja(db)
    loja.tempo_estimado_min = d.minutos
    _registrar(db, usuario, "tempo_estimado", f"{d.minutos} min")
    db.commit()
    return {"ok": True, "tempo_estimado_min": d.minutos}
