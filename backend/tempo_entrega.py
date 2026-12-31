"""Tempo de entrega calculado das entregas reais da loja.

Estimativa = mediana (chegada -> entregue) dos pedidos entregues nos
últimos 30 dias, mostrada como faixa. Por bairro quando há amostras
suficientes dele; senão a geral. Sem dados suficientes, vale o tempo
configurado. O ajuste manual do vendedor (tempo_manual_min) tem
prioridade enquanto estiver definido.
"""
from datetime import datetime, timedelta, timezone
from statistics import median

from models import Configuracao, Pedido

MIN_AMOSTRAS = 5
JANELA_DIAS = 30


def _utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def _duracoes(db, bairro=None):
    desde = datetime.now(timezone.utc) - timedelta(days=JANELA_DIAS)
    consulta = db.query(Pedido).filter(
        Pedido.status == "entregue", Pedido.entregue_em.is_not(None),
        Pedido.criado_em >= desde)
    if bairro:
        consulta = consulta.filter(Pedido.bairro == bairro)
    tempos = []
    for p in consulta.all():
        minutos = (_utc(p.entregue_em) - _utc(p.criado_em)).total_seconds() / 60
        if 5 <= minutos <= 240:  # fora disso é esquecimento, não entrega
            tempos.append(minutos)
    return tempos


def _faixa(centro):
    margem = max(5, round(centro * 0.2 / 5) * 5)
    baixo = max(5, int(round((centro - margem) / 5) * 5))
    alto = int(round((centro + margem) / 5) * 5)
    if alto <= baixo:
        alto = baixo + 10
    return baixo, alto


def estimativa(db, bairro=None):
    """{min, max, texto, fonte, amostras} — fonte: manual|bairro|geral|configurado"""
    loja = db.query(Configuracao).first()
    manual = getattr(loja, "tempo_manual_min", None) if loja else None
    if manual:
        baixo, alto = _faixa(manual)
        return {"min": baixo, "max": alto, "texto": f"{baixo}–{alto} min",
                "fonte": "manual", "amostras": 0}
    if bairro:
        tempos = _duracoes(db, bairro)
        if len(tempos) >= MIN_AMOSTRAS:
            baixo, alto = _faixa(median(tempos))
            return {"min": baixo, "max": alto, "texto": f"{baixo}–{alto} min",
                    "fonte": "bairro", "amostras": len(tempos)}
    tempos = _duracoes(db)
    if len(tempos) >= MIN_AMOSTRAS:
        baixo, alto = _faixa(median(tempos))
        return {"min": baixo, "max": alto, "texto": f"{baixo}–{alto} min",
                "fonte": "geral", "amostras": len(tempos)}
    base = (loja.tempo_estimado_min if loja else None) or 40
    baixo, alto = _faixa(base)
    return {"min": baixo, "max": alto, "texto": f"{baixo}–{alto} min",
            "fonte": "configurado", "amostras": len(tempos)}
