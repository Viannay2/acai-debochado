from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import get_db, somente_admin, somente_loja
from models import (Categoria, Cliente, Complemento, Configuracao,
                    ItemPedido, Mensagem, Pedido, Produto,
                    RegistroOperacao, Usuario, agora)
from tempo_entrega import estimativa
from routes.horarios import Agendamento
from routes.recursos import Banner, ligada
from routes.produtos import vende_no_canal

router = APIRouter(prefix="/painel", dependencies=[Depends(somente_loja)])
FECHADOS = ("entregue", "cancelado")
FUSO = ZoneInfo("America/Sao_Paulo")

class Mudanca(BaseModel):
    status: Literal["confirmado", "montando", "pronto", "cancelado",
                    "em_entrega", "entregue"]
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
        "canal": p.canal or "delivery",
        "identificacao": p.identificacao,
        "troco_para": float(p.troco_para) if p.troco_para else None,
        "endereco": (f"🏪 Presencial" +
                     (f" · {p.identificacao}" if p.identificacao else "")
                     if (p.canal or "delivery") == "presencial"
                     else f"{p.endereco} - {p.bairro}"),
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
    por_canal = {c: {"pedidos": 0, "total": 0.0}
                 for c in ("delivery", "presencial")}
    total = 0.0
    for p in validos:
        _, valor = _total(db, p)
        total += valor
        por_pagamento[p.forma_pagamento] = round(
            por_pagamento.get(p.forma_pagamento, 0.0) + valor, 2)
        canal = p.canal if p.canal in por_canal else "delivery"
        por_canal[canal]["pedidos"] += 1
        por_canal[canal]["total"] = round(por_canal[canal]["total"] + valor, 2)
    return {
        "dia": hoje.isoformat(),
        "pedidos": len(validos),
        "entregues": sum(p.status == "entregue" for p in validos),
        "em_andamento": sum(p.status not in FECHADOS for p in validos),
        "cancelados": len(cancelados),
        "total_vendido": round(total, 2),
        "ticket_medio": round(total / len(validos), 2) if validos else 0.0,
        "por_pagamento": por_pagamento,
        "por_canal": por_canal,
        "gorjetas": round(sum(float(p.gorjeta or 0) for p in validos), 2),
    }

@router.put("/pedidos/{id}")
def mudar(id: int, d: Mudanca, db=Depends(get_db)):
    p = db.get(Pedido, id)
    if not p or p.status in FECHADOS:
        raise HTTPException(400, "Pedido não pode ser alterado")
    if d.status == "entregue":
        # Retirada no balcão: presencial fecha sem motoboy.
        if (p.canal or "delivery") != "presencial":
            raise HTTPException(400, "Pedido de delivery é finalizado "
                                     "pelo motoboy")
        p.entregue_em = agora()
    if d.status == "em_entrega":
        if (p.canal or "delivery") == "presencial":
            raise HTTPException(400, "Pedido presencial não sai p/ entrega")
        u = db.get(Usuario, d.entregador_id or 0)
        if not u or u.papel != "entregador" or not u.ativo:
            raise HTTPException(400, "Escolha um entregador")
        p.entregador_id = u.id
        p.saiu_em = agora()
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
        "tempo_estimado_min": estimativa(db)["max"],
        "tempo_entrega": estimativa(db),
        "tempo_manual_min": loja.tempo_manual_min,
        "largura_impressora": loja.largura_impressora or 80,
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
    minutos: int = Field(ge=0, le=180)  # 0 = voltar ao automático

@router.put("/operacao/tempo")
def ajustar_tempo(d: Tempo, db=Depends(get_db),
                  usuario=Depends(somente_loja)):
    loja = _loja(db)
    if d.minutos == 0:  # automático: média real das entregas
        loja.tempo_manual_min = None
        loja.tempo_manual_em = None
        _registrar(db, usuario, "tempo_automatico", "")
    else:  # correção manual do momento, tem prioridade
        loja.tempo_manual_min = d.minutos
        loja.tempo_manual_em = agora()
        loja.tempo_estimado_min = d.minutos
        _registrar(db, usuario, "tempo_estimado", f"{d.minutos} min")
    db.commit()
    est = estimativa(db)
    return {"ok": True, "tempo_estimado_min": est["max"],
            "tempo_entrega": est, "tempo_manual_min": loja.tempo_manual_min}

# --- Relatórios de vendas (só administrador) ---

@router.get("/relatorios", dependencies=[Depends(somente_admin)])
def relatorios(periodo: str = "7d", db=Depends(get_db)):
    """Vendas por período — informação privilegiada, só administrador.

    periodo: hoje | 7d | 30d | mes (mês atual). Sem venda = zero/vazio.
    """
    hoje = datetime.now(FUSO).date()
    if periodo == "hoje":
        primeiro = hoje
    elif periodo == "7d":
        primeiro = hoje - timedelta(days=6)
    elif periodo == "30d":
        primeiro = hoje - timedelta(days=29)
    elif periodo == "mes":
        primeiro = hoje.replace(day=1)
    else:
        raise HTTPException(400, "Período inválido")
    inicio = datetime.combine(primeiro, time.min, FUSO).astimezone(timezone.utc)
    fim = datetime.combine(hoje + timedelta(days=1), time.min,
                           FUSO).astimezone(timezone.utc)
    pedidos = (db.query(Pedido).filter(Pedido.criado_em >= inicio,
                                       Pedido.criado_em < fim).all())
    validos = [p for p in pedidos if p.status != "cancelado"]
    cancelados = [p for p in pedidos if p.status == "cancelado"]

    def local(p):
        c = p.criado_em
        if c.tzinfo is None:
            c = c.replace(tzinfo=timezone.utc)
        return c.astimezone(FUSO)

    por_dia = {}
    d = primeiro
    while d <= hoje:
        por_dia[d.isoformat()] = {"dia": d.isoformat(), "pedidos": 0,
                                  "total": 0.0}
        d += timedelta(days=1)
    por_pagamento, produtos, horas, motoboys = {}, {}, {}, {}
    por_canal = {c: {"pedidos": 0, "total": 0.0}
                 for c in ("delivery", "presencial")}
    total = gorjetas = 0.0
    tempos = []
    for p in validos:
        itens, valor = _total(db, p)
        total += valor
        gorjetas += float(p.gorjeta or 0)
        dia = local(p).date().isoformat()
        if dia in por_dia:
            por_dia[dia]["pedidos"] += 1
            por_dia[dia]["total"] = round(por_dia[dia]["total"] + valor, 2)
        por_pagamento[p.forma_pagamento] = round(
            por_pagamento.get(p.forma_pagamento, 0.0) + valor, 2)
        canal = p.canal if p.canal in por_canal else "delivery"
        por_canal[canal]["pedidos"] += 1
        por_canal[canal]["total"] = round(por_canal[canal]["total"] + valor, 2)
        hora = local(p).hour
        horas[hora] = horas.get(hora, 0) + 1
        for i in itens:
            pr = produtos.setdefault(i.nome_produto,
                                     {"nome": i.nome_produto,
                                      "quantidade": 0, "total": 0.0})
            pr["quantidade"] += i.quantidade
            pr["total"] = round(pr["total"]
                                + float(i.preco_unitario) * i.quantidade, 2)
        if p.status == "entregue" and p.entregue_em and p.criado_em \
                and (p.canal or "delivery") == "delivery":
            minutos = ((p.entregue_em.replace(tzinfo=timezone.utc)
                        if p.entregue_em.tzinfo is None else p.entregue_em)
                       - (p.criado_em.replace(tzinfo=timezone.utc)
                          if p.criado_em.tzinfo is None
                          else p.criado_em)).total_seconds() / 60
            if 5 <= minutos <= 240:
                tempos.append(minutos)
        if p.entregador_id and p.status == "entregue":
            u = db.get(Usuario, p.entregador_id)
            nome = u.nome if u else f"Motoboy {p.entregador_id}"
            m = motoboys.setdefault(nome, {"nome": nome, "entregas": 0,
                                           "gorjetas": 0.0})
            m["entregas"] += 1
            m["gorjetas"] = round(m["gorjetas"] + float(p.gorjeta or 0), 2)
    return {
        "periodo": periodo,
        "inicio": primeiro.isoformat(), "fim": hoje.isoformat(),
        "total_vendido": round(total, 2),
        "pedidos": len(validos),
        "ticket_medio": round(total / len(validos), 2) if validos else 0.0,
        "entregues": sum(p.status == "entregue" for p in validos),
        "em_andamento": sum(p.status not in FECHADOS for p in validos),
        "cancelados": len(cancelados),
        "gorjetas": round(gorjetas, 2),
        "tempo_medio_entrega_min": (round(sum(tempos) / len(tempos))
                                    if tempos else None),
        "por_dia": list(por_dia.values()),
        "por_pagamento": por_pagamento,
        "por_canal": por_canal,
        "produtos_mais_vendidos": sorted(
            produtos.values(), key=lambda x: -x["quantidade"])[:10],
        "horarios_pico": [{"hora": h, "pedidos": horas.get(h, 0)}
                          for h in range(24)],
        "motoboys": sorted(motoboys.values(), key=lambda x: -x["entregas"]),
        "tempo_entrega": estimativa(db),
    }

# --- PDV: venda presencial (balcão/mesa), admin e atendente ---
# Mesmo cardápio e mesma montagem do delivery; item só presencial
# (ex.: Coca de vidro) vende aqui e não no cardápio online.
# Sem taxa de entrega; entra no dashboard p/ preparo e nos relatórios
# separada por canal. Atendente vende, mas não muda preço/canal.

@router.get("/pdv/produtos")
def pdv_produtos(db=Depends(get_db)):
    if not ligada(db, "venda_presencial"):
        raise HTTPException(403, "Venda presencial está desligada "
                                 "em Recursos")
    from routes.configuracoes import pagamentos
    loja = _loja(db)
    produtos = [p for p in db.query(Produto).filter_by(ativo=True)
                .order_by(Produto.id) if vende_no_canal(p, "presencial")]
    # Mais vendidos (todos os canais) p/ botões grandes de um toque
    contagem = {}
    for i in db.query(ItemPedido).all():
        if i.produto_id:
            contagem[i.produto_id] = contagem.get(i.produto_id, 0) + i.quantidade
    mais = sorted((p.id for p in produtos),
                  key=lambda pid: -contagem.get(pid, 0))[:8]
    return {
        "categorias": [{"id": c.id, "nome": c.nome}
                       for c in db.query(Categoria).order_by(Categoria.id)],
        "produtos": [{
            "id": p.id, "nome": p.nome, "descricao": p.descricao,
            "preco": float(p.preco), "foto_url": p.foto_url,
            "categoria_id": p.categoria_id, "tipo": p.tipo or "simples",
            "canal": p.canal or "ambos",
            "itens_gratis": p.itens_gratis,
            "preco_extra": float(p.preco_extra)
                           if p.preco_extra is not None else None,
            "complementos": [{"id": c.id, "nome": c.nome,
                              "preco": float(c.preco), "grupo": c.grupo}
                             for c in db.query(Complemento)
                             .filter_by(produto_id=p.id)
                             .order_by(Complemento.id)],
        } for p in produtos],
        "mais_vendidos": [pid for pid in mais if contagem.get(pid)],
        "itens_gratis": loja.itens_gratis if loja.itens_gratis is not None else 5,
        "preco_extra": float(loja.preco_extra)
                       if loja.preco_extra is not None else 2.0,
        "pagamentos": pagamentos(db, loja),
        "montar_acai": ligada(db, "montar_acai"),
        "montar_hamburguer": ligada(db, "montar_hamburguer"),
        "largura_impressora": loja.largura_impressora or 80,
        "nome_loja": loja.nome_loja,
    }

class ItemPDV(BaseModel):
    produto_id: int
    complementos: list[int] = []
    excluidos: list[int] = []
    quantidade: int = Field(ge=1, le=50)

class VendaPDV(BaseModel):
    identificacao: str = Field("", max_length=80)  # nome ou mesa
    forma_pagamento: Literal["dinheiro", "pix_online", "pix_entrega",
                             "debito_entrega", "credito_entrega"]
    troco_para: float | None = Field(None, ge=0)
    observacao: str = Field("", max_length=300)
    itens: list[ItemPDV] = Field(min_length=1)

@router.post("/pdv/venda")
def pdv_venda(d: VendaPDV, db=Depends(get_db),
              usuario=Depends(somente_loja)):
    import secrets
    from decimal import Decimal
    from routes.configuracoes import pagamentos
    from routes.pedidos import montar_item, _pix_do_pedido
    if not ligada(db, "venda_presencial"):
        raise HTTPException(403, "Venda presencial está desligada "
                                 "em Recursos")
    loja = _loja(db)
    aceitos = pagamentos(db, loja)
    permitido = {
        "dinheiro": aceitos["dinheiro"],
        "pix_online": aceitos["pix_online"],
        "pix_entrega": aceitos["pix"],
        "debito_entrega": aceitos["debito_entrega"],
        "credito_entrega": aceitos["credito_entrega"],
    }[d.forma_pagamento]
    if not permitido:
        raise HTTPException(400, "Forma de pagamento não aceita pela loja")
    montados = [(item, *montar_item(db, loja, item, canal="presencial"))
                for item in d.itens]
    total = sum(preco * item.quantidade
                for item, _p, preco, _d, _c, _e in montados)
    if d.forma_pagamento == "dinheiro" and d.troco_para \
            and Decimal(str(d.troco_para)) < total:
        raise HTTPException(400, "Troco para valor menor que o total")
    # Cliente balcão único: venda presencial não cria conta nem código.
    cliente = db.query(Cliente).filter_by(telefone="0000000000").first()
    if not cliente:
        cliente = Cliente(nome="Balcão", telefone="0000000000")
        db.add(cliente)
        db.flush()
    pedido = Pedido(
        codigo=secrets.token_hex(3).upper(),
        token_acompanhamento=secrets.token_urlsafe(24),
        cliente_id=cliente.id, endereco="Loja (presencial)",
        bairro="Presencial", taxa_entrega=0, canal="presencial",
        identificacao=d.identificacao.strip() or None,
        troco_para=(Decimal(str(d.troco_para))
                    if d.forma_pagamento == "dinheiro" and d.troco_para
                    else None),
        forma_pagamento=d.forma_pagamento, observacao=d.observacao,
        # Pago no balcão (dinheiro/Pix na loja/maquininha) já confirmado;
        # Pix pelo site aguarda o cliente pagar e a loja confirmar.
        pagamento_status=("aguardando_pix"
                          if d.forma_pagamento == "pix_online"
                          else "confirmado"))
    db.add(pedido)
    db.flush()
    for item, p, preco, detalhes, comps, excluidos in montados:
        db.add(ItemPedido(
            pedido_id=pedido.id, nome_produto=p.nome,
            complementos=detalhes, detalhes=detalhes, produto_id=p.id,
            complementos_ids=",".join(str(c.id) for c in comps),
            excluidos_ids=",".join(str(c.id) for c in excluidos),
            quantidade=item.quantidade, preco_unitario=preco))
    _registrar(db, usuario, "venda_presencial",
               f"#{pedido.codigo} R$ {float(total):.2f}")
    db.commit()
    resposta = {"codigo": pedido.codigo, "total": float(total),
                "forma_pagamento": d.forma_pagamento,
                "troco": (round(float(d.troco_para) - float(total), 2)
                          if d.troco_para else None)}
    if d.forma_pagamento == "pix_online":
        resposta["pix"] = _pix_do_pedido(loja, pedido, total)
    return resposta
