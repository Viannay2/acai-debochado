from decimal import Decimal
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field, field_validator
from auth import get_db, somente_admin
from models import Bairro, Configuracao, Usuario
from routes.produtos import salvar_foto
from routes.recursos import definida, definir, ligada
from tempo_entrega import estimativa

router = APIRouter(tags=["Configurações"])
admin = [Depends(somente_admin)]

class Loja(BaseModel):
    nome_loja: str = Field(min_length=2, max_length=100)
    whatsapp: str = Field(pattern=r"^\d{10,11}$")
    aberta: bool
    itens_gratis: int = Field(5, ge=-1, le=100)  # -1 = ilimitado
    preco_extra: Decimal = Field(2, ge=0)
    # Pagamentos: liga/desliga mora em Recursos (fonte única); aqui só
    # aceitamos o campo antigo p/ gravar na mesma chave, sem divergir.
    aceita_dinheiro: bool | None = None  # interruptor mora em Recursos
    aceita_pix: bool | None = None  # interruptor mora em Recursos
    aceita_debito_entrega: bool | None = None  # interruptor mora em Recursos
    aceita_credito_entrega: bool | None = None  # interruptor mora em Recursos
    pix_chave: str | None = Field("", max_length=100)
    pix_nome: str | None = Field("", max_length=100)
    pix_cidade: str | None = Field("", max_length=60)
    # Gateway futuro (cartão online / Pix automático): estrutura pronta,
    # cobrança só quando houver conta conectada de verdade.
    gateway_provedor: str | None = Field("", max_length=40)
    gateway_public_key: str | None = Field("", max_length=200)
    gateway_secret: str | None = Field("", max_length=300)  # vazio = mantém
    aceita_debito_online: bool | None = None  # interruptor mora em Recursos
    aceita_credito_online: bool | None = None  # interruptor mora em Recursos
    aceita_pix_automatico: bool | None = None  # interruptor mora em Recursos
    # Cadastro da empresa (nome_loja = nome fantasia)
    razao_social: str | None = Field("", max_length=150)
    cnpj: str | None = Field("", max_length=18)
    mostrar_cnpj: bool = False
    endereco_rua: str | None = Field("", max_length=150)
    endereco_numero: str | None = Field("", max_length=20)
    endereco_bairro: str | None = Field("", max_length=80)
    endereco_cidade: str | None = Field("", max_length=80)
    endereco_uf: str | None = Field("", max_length=2)
    endereco_cep: str | None = Field("", max_length=9)
    telefone_loja: str | None = Field("", max_length=20)
    email_loja: str | None = Field("", max_length=120)
    horario: str | None = Field("", max_length=200)
    largura_impressora: int = Field(80, ge=58, le=80)  # térmica 58/80mm

    @field_validator("cnpj")
    @classmethod
    def validar_cnpj(cls, valor):
        digitos = "".join(c for c in (valor or "") if c.isdigit())
        if not digitos:
            return ""
        if len(digitos) != 14 or len(set(digitos)) == 1:
            raise ValueError("CNPJ inválido")
        for tamanho, pesos in ((12, range(5, 1, -1)), (13, range(6, 1, -1))):
            pesos = list(pesos) + list(range(9, 1, -1))
            soma = sum(int(d) * p for d, p in zip(digitos, pesos))
            resto = soma % 11
            esperado = 0 if resto < 2 else 11 - resto
            if int(digitos[tamanho]) != esperado:
                raise ValueError("CNPJ inválido")
        return (f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/"
                f"{digitos[8:12]}-{digitos[12:]}")

    @field_validator("endereco_uf")
    @classmethod
    def validar_uf(cls, valor):
        valor = (valor or "").strip().upper()
        if valor and (len(valor) != 2 or not valor.isalpha()):
            raise ValueError("UF inválida")
        return valor

    @field_validator("endereco_cep")
    @classmethod
    def validar_cep(cls, valor):
        digitos = "".join(c for c in (valor or "") if c.isdigit())
        if not digitos:
            return ""
        if len(digitos) != 8:
            raise ValueError("CEP inválido")
        return f"{digitos[:5]}-{digitos[5:]}"

    @field_validator("email_loja")
    @classmethod
    def validar_email(cls, valor):
        valor = (valor or "").strip()
        if valor and ("@" not in valor or "." not in valor.split("@")[-1]):
            raise ValueError("E-mail inválido")
        return valor

    @field_validator("telefone_loja")
    @classmethod
    def validar_telefone(cls, valor):
        digitos = "".join(c for c in (valor or "") if c.isdigit())
        if digitos and not 10 <= len(digitos) <= 11:
            raise ValueError("Telefone inválido")
        return digitos

def empresa_publica(loja):
    """Dados da empresa p/ cliente: só campos preenchidos.

    CNPJ só aparece se a loja ligar "mostrar CNPJ".
    """
    if not loja:
        return {}
    endereco = ", ".join(x for x in [
        " ".join(y for y in [loja.endereco_rua, loja.endereco_numero] if y),
        loja.endereco_bairro,
        " - ".join(y for y in [loja.endereco_cidade, loja.endereco_uf] if y),
        ("CEP " + loja.endereco_cep) if loja.endereco_cep else None,
    ] if x)
    dados = {
        "nome_fantasia": loja.nome_loja,
        "razao_social": loja.razao_social,
        "cnpj": loja.cnpj if loja.mostrar_cnpj else None,
        "endereco": endereco or None,
        "telefone": loja.telefone_loja,
        "whatsapp": loja.whatsapp,
        "email": loja.email_loja,
        "horario": loja.horario,
    }
    return {k: v for k, v in dados.items() if v}

# chave em Recursos -> coluna antiga (só p/ quem já tinha configurado)
_PAGAMENTOS = {
    "pagamento_pix": "aceita_pix",
    "pagamento_dinheiro": "aceita_dinheiro",
    "pagamento_debito_entrega": "aceita_debito_entrega",
    "pagamento_credito_entrega": "aceita_credito_entrega",
    "pagamento_debito_online": "aceita_debito_online",
    "pagamento_credito_online": "aceita_credito_online",
    "pagamento_pix_automatico": "aceita_pix_automatico",
}

def _aceita(db, loja, chave):
    """Fonte única: a chave em Recursos.

    Se a loja nunca mexeu no interruptor novo, vale o que ela já tinha
    marcado nas Configurações (coluna aceita_*), p/ não mudar nada.
    """
    valor = definida(db, chave) if db is not None else None
    if valor is not None:
        return valor
    antigo = getattr(loja, _PAGAMENTOS[chave], None) if loja else None
    return bool(antigo) if antigo is not None else ligada(db, chave) \
        if db is not None else chave not in (
            "pagamento_debito_online", "pagamento_credito_online",
            "pagamento_pix_automatico")

def pagamentos(db, loja):
    """Formas de pagamento que o cliente pode escolher hoje."""
    if not loja:
        return {"dinheiro": True, "pix": True, "pix_online": False,
                "debito_entrega": True, "credito_entrega": True,
                "debito_online": False, "credito_online": False,
                "pix_automatico": False}
    gateway = bool(loja.gateway_provedor and loja.gateway_secret)
    pix = _aceita(db, loja, "pagamento_pix")
    return {
        "dinheiro": _aceita(db, loja, "pagamento_dinheiro"),
        "pix": pix,
        "pix_online": bool(pix and loja.pix_chave
                           and (db is None or ligada(db, "pix_online"))),
        "debito_entrega": _aceita(db, loja, "pagamento_debito_entrega"),
        "credito_entrega": _aceita(db, loja, "pagamento_credito_entrega"),
        # Online só aparece p/ cliente quando o gateway cobrar de verdade;
        # por ora fica "em breve" nas configurações, sem fingir cobrança.
        "debito_online": False,
        "credito_online": False,
        "pix_automatico": False,
        "gateway_conectado": gateway,
    }

class NovoBairro(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    taxa: Decimal = Field(ge=0)

def obter_loja(db):
    loja = db.query(Configuracao).first()
    if not loja:
        loja = Configuracao()
        db.add(loja)
    return loja

@router.get("/loja", dependencies=admin)
def ver_loja(db=Depends(get_db)):
    loja = db.query(Configuracao).first()
    if not loja:
        return None
    dados = {c.name: getattr(loja, c.name)
             for c in Configuracao.__table__.columns}
    dados.pop("gateway_secret", None)  # segredo nunca sai do servidor
    for chave, campo in _PAGAMENTOS.items():
        dados[campo] = _aceita(db, loja, chave)
    dados["gateway_configurado"] = bool(loja.gateway_secret)
    if dados.get("preco_extra") is not None:
        dados["preco_extra"] = float(dados["preco_extra"])
    return dados

@router.put("/loja", dependencies=admin)
def salvar_loja(dados: Loja, db=Depends(get_db)):
    loja = obter_loja(db)
    for campo, valor in dados.model_dump().items():
        if campo == "gateway_secret" and not valor:
            continue  # campo vazio na tela não apaga o segredo salvo
        if campo in _PAGAMENTOS.values():
            # Interruptor de pagamento mora em Recursos: grava na chave
            # (fonte única). Ausente/None = não mexe.
            if valor is not None:
                chave = next(k for k, v in _PAGAMENTOS.items() if v == campo)
                definir(db, chave, valor)
            continue
        if valor is None:
            valor = ""
        setattr(loja, campo, valor)
    db.commit()
    return {"ok": True}

@router.get("/loja/publica")
def publica(db=Depends(get_db)):
    loja = db.query(Configuracao).first()
    if not loja:
        return {"nome": "Minha Loja", "logo": None, "aberta": False,
                "whatsapp": None, "itens_gratis": 5, "preco_extra": 2.0,
                "pagamentos": pagamentos(db, None), "empresa": {},
                "canais": {"delivery": ligada(db, "venda_delivery"),
                           "presencial": ligada(db, "venda_presencial")},
                "tempo_estimado_min": estimativa(db)["max"],
                "tempo_entrega": estimativa(db)}
    return {"nome": loja.nome_loja, "logo": loja.logo_url,
            "aberta": loja.aberta, "whatsapp": loja.whatsapp,
            "pausada": bool(loja.pausada),
            "aviso_pausa": loja.aviso_pausa if loja.pausada else None,
            "tempo_estimado_min": estimativa(db)["max"],
            "tempo_entrega": estimativa(db),
            "itens_gratis": loja.itens_gratis if loja.itens_gratis is not None else 5,
            "preco_extra": float(loja.preco_extra) if loja.preco_extra is not None else 2.0,
            "pagamentos": pagamentos(db, loja),
            "canais": {"delivery": ligada(db, "venda_delivery"),
                       "presencial": ligada(db, "venda_presencial")},
            # "Sobre a loja" desligado em Recursos: nenhum dado da empresa
            "empresa": empresa_publica(loja) if ligada(db, "sobre_loja")
                       else {}}

@router.put("/loja/logo", dependencies=admin)
def enviar_logo(foto: UploadFile = File(...), db=Depends(get_db)):
    obter_loja(db).logo_url = salvar_foto(foto)
    db.commit()
    return {"ok": True}

@router.get("/bairros")
def listar_bairros(db=Depends(get_db)):
    return db.query(Bairro).order_by(Bairro.nome).all()

@router.post("/bairros", dependencies=admin)
def criar_bairro(dados: NovoBairro, db=Depends(get_db)):
    db.add(Bairro(**dados.model_dump()))
    db.commit()
    return {"ok": True}

@router.delete("/bairros/{id}", dependencies=admin)
def apagar_bairro(id: int, db=Depends(get_db)):
    db.query(Bairro).filter_by(id=id).delete()
    db.commit()
    return {"ok": True}

@router.delete("/entregadores/{id}", dependencies=admin)
def desativar_entregador(id: int, db=Depends(get_db)):
    db.query(Usuario).filter_by(id=id, papel="entregador").update(
        {"ativo": False, "latitude": None, "longitude": None})
    db.commit()
    return {"ok": True}
