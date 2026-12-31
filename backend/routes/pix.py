"""Pix copia-e-cola (BR Code / EMV) gerado na loja, sem PSP.

O código carrega chave, valor e identificação do pedido. A confirmação
do recebimento é manual no painel — sem empresa de pagamento (gateway)
não há como saber automaticamente que o dinheiro caiu.
"""
import re
import unicodedata
from decimal import Decimal


def _campo(id_, valor):
    return f"{id_}{len(valor):02d}{valor}"


def _texto(valor, limite):
    # Nome/cidade do recebedor: maiúsculas, sem acento, tamanho do padrão
    sem_acento = unicodedata.normalize("NFKD", valor or "")
    limpo = "".join(c for c in sem_acento if not unicodedata.combining(c))
    limpo = re.sub(r"[^A-Za-z0-9 ]", "", limpo).strip().upper()
    return (limpo or "LOJA")[:limite]


def _crc16(payload):
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def codigo_pix(chave, nome, cidade, valor, txid):
    """Monta o BR Code estático com valor. txid identifica o pedido."""
    chave = (chave or "").strip()
    if not chave:
        return None
    valor = Decimal(valor).quantize(Decimal("0.01"))
    txid = re.sub(r"[^A-Za-z0-9]", "", txid or "")[:25] or "***"
    conta = _campo("00", "BR.GOV.BCB.PIX") + _campo("01", chave)
    payload = (
        _campo("00", "01")
        + _campo("26", conta)
        + _campo("52", "0000")
        + _campo("53", "986")
        + _campo("54", f"{valor:.2f}")
        + _campo("58", "BR")
        + _campo("59", _texto(nome, 25))
        + _campo("60", _texto(cidade, 15))
        + _campo("62", _campo("05", txid))
        + "6304"
    )
    return payload + _crc16(payload)


def qr_svg(codigo):
    """QR Code em SVG (segno, biblioteca leve). None se indisponível."""
    if not codigo:
        return None
    try:
        import io

        import segno
        buffer = io.BytesIO()
        segno.make(codigo, error="m").save(buffer, kind="svg", scale=6,
                                           border=2, dark="#2a0a3a")
        return buffer.getvalue().decode("utf-8")
    except Exception:
        return None
