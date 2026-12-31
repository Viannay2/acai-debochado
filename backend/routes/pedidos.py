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
from tempo_entrega import estimativa
from routes.configuracoes import pagamentos
from routes.produtos import vende_no_canal
from routes.pix import codigo_pix, qr_svg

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
    # pix = Pix gerado na hora; *_entrega = paga p/ motoboy/na loja.
    # "cartao"/"pix" antigos continuam aceitos p/ não quebrar cliente velho.
    forma_pagamento: Literal["dinheiro", "pix", "pix_online", "pix_entrega",
                             "cartao", "debito_entrega", "credito_entrega"]
    observacao: str = Field("", max_length=300)
    agendado_para: str | None = None
    itens: list[Item] = Field(min_length=1)

def _nomes(comps):
    return ", ".join(c.nome for c in comps)

def montar_item(db, loja, item, canal="delivery"):
    """Valida a montagem e calcula preço/detalhes no servidor.

    Açaí: acompanhamentos no meio/em cima, calda escolha única;
    a loja configura quantos itens vão grátis e o preço do extra.
    Hambúrguer: vem completo; cliente tira ingrediente e soma extra.
    """
    p = db.get(Produto, item.produto_id)
    if not p or not p.ativo:
        raise HTTPException(400, "Produto indisponível")
    if not vende_no_canal(p, canal):
        raise HTTPException(400, f"{p.nome} não é vendido por "
                            + ("delivery" if canal == "delivery"
                               else "venda presencial"))
    comps = [db.get(Complemento, i) for i in dict.fromkeys(item.complementos)]
    excluidos = [db.get(Complemento, i) for i in dict.fromkeys(item.excluidos)]
    if any(c is None or c.produto_id != p.id for c in comps + excluidos):
        raise HTTPException(400, "Complemento inválido")
    tipo = p.tipo or "simples"
    # Montar desligado em Recursos: produto vai simples, sem montagem
    if tipo == "acai" and (comps or excluidos) \
            and not ligada(db, "montar_acai"):
        raise HTTPException(400, "Montar açaí está desligado pela loja")
    if tipo == "hamburguer" and (comps or excluidos) \
            and not ligada(db, "montar_hamburguer"):
        raise HTTPException(400, "Montar hambúrguer está desligado pela loja")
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
    if not ligada(db, "venda_delivery"):
        raise HTTPException(400, "A loja não está vendendo por delivery "
                                 "no momento")
    quando, obs = None, d.observacao
    if d.agendado_para:
        if not ligada(db, "agendamento") or d.agendado_para not in opcoes(db):
            raise HTTPException(400, "Horário indisponível")
        quando = datetime.fromisoformat(d.agendado_para)
        obs = f"⏰ AGENDADO {quando:%d/%m às %H:%M}. {obs}"[:300]
    elif not loja.aberta:
        raise HTTPException(400, "A loja está fechada")
    elif loja.pausada:
        raise HTTPException(400, loja.aviso_pausa
                            or "Estamos pausados por alguns minutos. "
                               "Volte já já!")
    aceitos = pagamentos(db, loja)
    forma = {"cartao": "credito_entrega"}.get(d.forma_pagamento, d.forma_pagamento)
    if forma == "pix":  # cliente antigo: online se houver chave, senão entrega
        forma = "pix_online" if aceitos["pix_online"] else "pix_entrega"
    permitido = {
        "dinheiro": aceitos["dinheiro"],
        "pix_online": aceitos["pix_online"],
        "pix_entrega": aceitos["pix"],
        "debito_entrega": aceitos["debito_entrega"],
        "credito_entrega": aceitos["credito_entrega"],
    }[forma]
    if not permitido:
        raise HTTPException(400, "Forma de pagamento não aceita pela loja")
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
    if ligada(db, "conta_cliente") and not cliente.codigo_hash:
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
                    forma_pagamento=forma, observacao=obs, canal="delivery",
                    pagamento_status=("aguardando_pix" if forma == "pix_online"
                                      else "na_entrega"))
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
                "total": float(total), "whatsapp": loja.whatsapp,
                "forma_pagamento": forma,
                "pagamento_status": pedido.pagamento_status}
    if forma == "pix_online":
        resposta["pix"] = _pix_do_pedido(loja, pedido, total)
    if codigo_acesso:
        # Só no 1º pedido: quem já tem código entra com ele.
        # Devolver acesso a quem só digitou o número vazaria o histórico.
        resposta["codigo_acesso"] = codigo_acesso
        resposta["cliente_token"] = token_cliente(cliente)
    return resposta

def _pix_do_pedido(loja, pedido, valor, sufixo=""):
    codigo = codigo_pix(loja.pix_chave, loja.pix_nome or loja.nome_loja,
                        loja.pix_cidade, valor, pedido.codigo + sufixo)
    return {"copia_e_cola": codigo, "qr_svg": qr_svg(codigo),
            "valor": float(valor)}

def _total(db, pedido):
    itens = db.query(ItemPedido).filter_by(pedido_id=pedido.id).all()
    return pedido.taxa_entrega + sum(
        i.preco_unitario * i.quantidade for i in itens)

def _por_token(db, token):
    p = db.query(Pedido).filter_by(token_acompanhamento=token).first()
    if not p:
        raise HTTPException(404, "Pedido não encontrado")
    return p

@router.get("/acompanhar/{token}")
def acompanhar(token: str, db=Depends(get_db)):
    p = _por_token(db, token)
    loja = db.query(Configuracao).first()
    total = _total(db, p)
    gorjeta = Decimal(p.gorjeta or 0)
    saida = {"codigo": p.codigo, "status": p.status, "id": p.id,
             "total": float(total), "gorjeta": float(gorjeta),
             "total_com_gorjeta": float(total + gorjeta),
             "forma_pagamento": p.forma_pagamento,
             "pagamento_status": p.pagamento_status,
             "gorjeta_status": p.gorjeta_status or "sem",
             # Estimativa pela média real (bairro do pedido, se houver dados)
             "tempo_entrega": estimativa(db, p.bairro)}
    # Motoboy do pedido: nome/foto p/ cliente; telefone só em entrega ativa
    if p.entregador_id and p.status in ("em_entrega", "entregue"):
        u = db.get(Usuario, p.entregador_id)
        if u:
            saida["motoboy"] = {
                "nome": u.nome,
                # Foto do motoboy desligada em Recursos: cliente não vê
                "foto_url": u.foto_url if ligada(db, "foto_motoboy")
                            else None,
                "telefone": u.telefone if p.status == "em_entrega" else None}
    if loja and p.forma_pagamento == "pix_online" and \
            p.pagamento_status in ("aguardando_pix", "cliente_diz_pago"):
        saida["pix"] = _pix_do_pedido(loja, p, total)
    if loja and gorjeta > 0 and p.gorjeta_status in (
            "aguardando_pix", "cliente_diz_pago"):
        saida["pix_gorjeta"] = _pix_do_pedido(loja, p, gorjeta, "G")
    return saida

@router.post("/acompanhar/{token}/ja-paguei")
def ja_paguei(token: str, db=Depends(get_db)):
    """Cliente avisa que pagou o Pix; a loja confirma no painel."""
    p = _por_token(db, token)
    if p.pagamento_status == "aguardando_pix":
        p.pagamento_status = "cliente_diz_pago"
    if p.gorjeta_status == "aguardando_pix":
        p.gorjeta_status = "cliente_diz_pago"
    db.commit()
    return {"ok": True, "pagamento_status": p.pagamento_status,
            "gorjeta_status": p.gorjeta_status}

class Gorjeta(BaseModel):
    valor: Decimal = Field(gt=0, le=500)

@router.post("/acompanhar/{token}/gorjeta")
def dar_gorjeta(token: str, d: Gorjeta, db=Depends(get_db)):
    """Gorjeta do motoboy registrada no pedido.

    Se o pedido foi Pix online (ou a loja tem chave Pix), gera Pix
    complementar do valor; senão fica p/ pagar na entrega.
    """
    p = _por_token(db, token)
    if not ligada(db, "gorjeta"):
        raise HTTPException(400, "Gorjeta está desligada pela loja")
    if p.status in ("cancelado",):
        raise HTTPException(400, "Pedido cancelado")
    loja = db.query(Configuracao).first()
    p.gorjeta = Decimal(p.gorjeta or 0) + d.valor
    if loja and loja.pix_chave and ligada(db, "pix_online") \
            and pagamentos(db, loja)["pix"]:
        p.gorjeta_status = "aguardando_pix"
    else:
        p.gorjeta_status = "na_entrega"
    db.commit()
    saida = {"ok": True, "gorjeta": float(p.gorjeta),
             "gorjeta_status": p.gorjeta_status}
    if p.gorjeta_status == "aguardando_pix":
        saida["pix_gorjeta"] = _pix_do_pedido(loja, p, p.gorjeta, "G")
    return saida
