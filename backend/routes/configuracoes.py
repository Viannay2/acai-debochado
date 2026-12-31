from decimal import Decimal
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field, field_validator
from auth import get_db, somente_admin
from models import Bairro, Configuracao, Usuario
from routes.produtos import salvar_foto

router = APIRouter(tags=["Configurações"])
admin = [Depends(somente_admin)]

class Loja(BaseModel):
    nome_loja: str = Field(min_length=2, max_length=100)
    whatsapp: str = Field(pattern=r"^\d{10,11}$")
    aberta: bool
    itens_gratis: int = Field(5, ge=-1, le=100)  # -1 = ilimitado
    preco_extra: Decimal = Field(2, ge=0)
    # Pagamentos: loja liga/desliga cada forma
    aceita_dinheiro: bool = True
    aceita_pix: bool = True
    aceita_debito_entrega: bool = True
    aceita_credito_entrega: bool = True
    pix_chave: str | None = Field("", max_length=100)
    pix_nome: str | None = Field("", max_length=100)
    pix_cidade: str | None = Field("", max_length=60)
    # Gateway futuro (cartão online / Pix automático): estrutura pronta,
    # cobrança só quando houver conta conectada de verdade.
    gateway_provedor: str | None = Field("", max_length=40)
    gateway_public_key: str | None = Field("", max_length=200)
    gateway_secret: str | None = Field("", max_length=300)  # vazio = mantém
    aceita_debito_online: bool = False
    aceita_credito_online: bool = False
    aceita_pix_automatico: bool = False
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

def pagamentos(loja):
    """Formas de pagamento que o cliente pode escolher hoje."""
    if not loja:
        return {"dinheiro": True, "pix": True, "pix_online": False,
                "debito_entrega": True, "credito_entrega": True,
                "debito_online": False, "credito_online": False,
                "pix_automatico": False}
    gateway = bool(loja.gateway_provedor and loja.gateway_secret)
    return {
        "dinheiro": bool(loja.aceita_dinheiro),
        "pix": bool(loja.aceita_pix),
        "pix_online": bool(loja.aceita_pix and loja.pix_chave),
        "debito_entrega": bool(loja.aceita_debito_entrega),
        "credito_entrega": bool(loja.aceita_credito_entrega),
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
                "pagamentos": pagamentos(None), "empresa": {}}
    return {"nome": loja.nome_loja, "logo": loja.logo_url,
            "aberta": loja.aberta, "whatsapp": loja.whatsapp,
            "itens_gratis": loja.itens_gratis if loja.itens_gratis is not None else 5,
            "preco_extra": float(loja.preco_extra) if loja.preco_extra is not None else 2.0,
            "pagamentos": pagamentos(loja),
            "empresa": empresa_publica(loja)}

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
