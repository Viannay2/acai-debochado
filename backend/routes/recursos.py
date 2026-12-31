from datetime import date, timedelta
from typing import Literal, get_args
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Column, Date, Integer, String
# Banner.pausado: atendente pausa a promoção sem apagar (ver entregas.py)
from auth import get_db, somente_admin
from database import Base
from routes.produtos import salvar_foto

router = APIRouter()
admin = [Depends(somente_admin)]
Nome = Literal[
    "banners", "compartilhar", "aviso", "agendamento", "jogo", "whatsapp",
    # Criados em 2026-12-31: nascem ligados (comportamento atual da loja)
    "montar_acai", "montar_hamburguer", "gorjeta", "foto_motoboy",
    "conta_cliente", "repetir_pedido", "conversa", "pix_online",
    "sobre_loja",
    # Pagamentos: fonte única aqui (Recursos); Configurações guarda só
    # os dados (chave Pix, credenciais). Sem linha na tabela, vale o
    # valor antigo das colunas aceita_* (ver configuracoes.pagamentos).
    "pagamento_pix", "pagamento_dinheiro", "pagamento_debito_entrega",
    "pagamento_credito_entrega", "pagamento_debito_online",
    "pagamento_credito_online", "pagamento_pix_automatico",
    # Modo da loja: só delivery, só presencial ou os dois.
    "venda_delivery", "venda_presencial", "imprimir_automatico",
]

# Padrão de cada chave quando a loja nunca mexeu nela.
PADRAO = {
    "whatsapp": True,
    "montar_acai": True, "montar_hamburguer": True, "gorjeta": True,
    "foto_motoboy": True, "conta_cliente": True, "repetir_pedido": True,
    "conversa": True, "pix_online": True, "sobre_loja": True,
    "pagamento_pix": True, "pagamento_dinheiro": True,
    "pagamento_debito_entrega": True, "pagamento_credito_entrega": True,
    # Gateway ainda "em breve": nasce desligado, como estava.
    "pagamento_debito_online": False, "pagamento_credito_online": False,
    "pagamento_pix_automatico": False,
    "venda_delivery": True, "venda_presencial": True,
    "imprimir_automatico": False,  # loja liga se tiver impressora
}

class Chave(Base):
    __tablename__ = "chaves"
    nome = Column(String(30), primary_key=True)
    ligada = Column(Boolean, default=False)

class Banner(Base):
    __tablename__ = "banners"
    id = Column(Integer, primary_key=True)
    titulo = Column(String(100))
    foto_url = Column(String(300), nullable=False)
    ate = Column(Date)
    pausado = Column(Boolean, default=False)

class Placar(Base):
    __tablename__ = "placar"
    id = Column(Integer, primary_key=True)
    apelido = Column(String(20), nullable=False)
    pontos = Column(Integer, nullable=False)
    dia = Column(Date, default=date.today)

class Pontuacao(BaseModel):
    apelido: str = Field(min_length=2, max_length=20)
    pontos: int = Field(ge=1, le=100)

def ligada(db, nome):
    c = db.get(Chave, nome)
    if c is not None and c.ligada is not None:
        return bool(c.ligada)
    return PADRAO.get(nome, False)

def definida(db, nome):
    """Valor gravado da chave, ou None se a loja nunca mexeu nela."""
    c = db.get(Chave, nome)
    return None if c is None or c.ligada is None else bool(c.ligada)

def definir(db, nome, valor):
    db.merge(Chave(nome=nome, ligada=bool(valor)))

@router.get("/recursos")
def ver(db=Depends(get_db)):
    return {n: ligada(db, n) for n in get_args(Nome)}

@router.put("/recursos/{nome}", dependencies=admin)
def mudar(nome: Nome, valor: bool, db=Depends(get_db)):
    db.merge(Chave(nome=nome, ligada=valor))
    db.commit()
    return {"ok": True}

@router.get("/banners")
def publicos(db=Depends(get_db)):
    if not ligada(db, "banners"):
        return []
    return [b for b in db.query(Banner)
            if not b.pausado and (not b.ate or b.ate >= date.today())]

@router.get("/banners/todos", dependencies=admin)
def todos(db=Depends(get_db)):
    return db.query(Banner).all()

@router.post("/banners", dependencies=admin)
def criar(titulo: str = Form(""), ate: str = Form(""),
          foto: UploadFile = File(...), db=Depends(get_db)):
    validade = date.fromisoformat(ate) if ate else None
    db.add(Banner(titulo=titulo[:100], ate=validade, foto_url=salvar_foto(foto)))
    db.commit()
    return {"ok": True}

@router.delete("/banners/{id}", dependencies=admin)
def apagar(id: int, db=Depends(get_db)):
    db.query(Banner).filter_by(id=id).delete()
    db.commit()
    return {"ok": True}

@router.get("/placar")
def placar(db=Depends(get_db)):
    segunda = date.today() - timedelta(days=date.today().weekday())
    return (db.query(Placar).filter(Placar.dia >= segunda)
            .order_by(Placar.pontos.desc()).limit(10).all())

@router.post("/placar")
def pontuar(d: Pontuacao, db=Depends(get_db)):
    if not ligada(db, "jogo"):
        raise HTTPException(400, "Jogo desligado")
    db.add(Placar(**d.model_dump()))
    db.commit()
    return {"ok": True}
