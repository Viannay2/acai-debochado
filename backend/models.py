from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, Numeric, String
from database import Base

def agora():
    return datetime.now(timezone.utc)

def chave():
    return Column(Integer, primary_key=True)

def dinheiro(**kw):
    return Column(Numeric(10, 2), nullable=False, **kw)

class Configuracao(Base):  # dados da loja
    __tablename__ = "configuracoes"
    id = chave()
    nome_loja = Column(String(100), default="Minha Loja")
    logo_url = Column(String(300))
    cor_principal = Column(String(7), default="#6A0DAD")
    whatsapp = Column(String(20))
    horario = Column(String(200))
    aberta = Column(Boolean, default=False)
    # Montar açaí: quantos acompanhamentos vão grátis (-1 = ilimitado)
    # e quanto custa cada item extra além do limite.
    itens_gratis = Column(Integer, default=5)
    preco_extra = Column(Numeric(10, 2), default=2)

class Usuario(Base):  # dono, atendente e entregadores
    __tablename__ = "usuarios"
    id = chave()
    nome = Column(String(100), nullable=False)
    login = Column(String(50), unique=True, nullable=False)
    senha_hash = Column(String(200), nullable=False)
    papel = Column(String(20), nullable=False)  # admin, atendente ou entregador
    ativo = Column(Boolean, default=True)
    latitude = Column(Float)
    longitude = Column(Float)
    localizado_em = Column(DateTime(timezone=True))

class Categoria(Base):
    __tablename__ = "categorias"
    id = chave()
    nome = Column(String(60), nullable=False)

class Produto(Base):
    __tablename__ = "produtos"
    id = chave()
    categoria_id = Column(ForeignKey("categorias.id"), nullable=False)
    nome = Column(String(100), nullable=False)
    descricao = Column(String(300))
    foto_url = Column(String(300))
    preco = dinheiro()
    ativo = Column(Boolean, default=True)
    tipo = Column(String(20), default="simples")  # simples, acai ou hamburguer
    # Só p/ açaí: vazio = usa a regra da loja; -1 = ilimitado neste tamanho
    itens_gratis = Column(Integer)
    preco_extra = Column(Numeric(10, 2))

class Complemento(Base):
    __tablename__ = "complementos"
    id = chave()
    produto_id = Column(ForeignKey("produtos.id"), nullable=False)
    nome = Column(String(60), nullable=False)
    preco = dinheiro(default=0)  # 0 = grátis
    # acompanhamento | meio | cima | calda | ingrediente | extra
    grupo = Column(String(20), default="acompanhamento")

class Bairro(Base):
    __tablename__ = "bairros"
    id = chave()
    nome = Column(String(80), nullable=False)
    taxa = dinheiro()

class Cliente(Base):
    __tablename__ = "clientes"
    id = chave()
    nome = Column(String(100), nullable=False)
    telefone = Column(String(20), unique=True, nullable=False)
    observacao_fixa = Column(String(300))
    codigo_hash = Column(String(200))  # código de acesso ao histórico

class Pedido(Base):
    __tablename__ = "pedidos"
    id = chave()
    codigo = Column(String(10), unique=True, nullable=False)
    token_acompanhamento = Column(String(64), unique=True, nullable=False)
    cliente_id = Column(ForeignKey("clientes.id"), nullable=False)
    entregador_id = Column(ForeignKey("usuarios.id"))
    endereco = Column(String(250), nullable=False)
    bairro = Column(String(80), nullable=False)
    taxa_entrega = dinheiro()
    forma_pagamento = Column(String(20), nullable=False)
    observacao = Column(String(300))
    status = Column(String(20), default="recebido")
    favorito = Column(Boolean, default=False)
    criado_em = Column(DateTime(timezone=True), default=agora)
    entregue_em = Column(DateTime(timezone=True))

class ItemPedido(Base):
    __tablename__ = "itens_pedido"
    id = chave()
    pedido_id = Column(ForeignKey("pedidos.id"), nullable=False)
    nome_produto = Column(String(100), nullable=False)
    complementos = Column(String(600))
    produto_id = Column(Integer)  # p/ repetir o pedido
    complementos_ids = Column(String(300))
    excluidos_ids = Column(String(300))
    detalhes = Column(String(600))  # montagem: meio/cima/calda, sem/completo
    quantidade = Column(Integer, nullable=False)
    preco_unitario = dinheiro()


class EnderecoCliente(Base):
    __tablename__ = "enderecos_cliente"
    id = chave()
    cliente_id = Column(ForeignKey("clientes.id"), nullable=False)
    rotulo = Column(String(40), default="Casa")
    endereco = Column(String(250), nullable=False)
    bairro_id = Column(Integer)
    bairro = Column(String(80))

class Mensagem(Base):  # conversa cliente <-> loja (e motoboy no pedido)
    __tablename__ = "mensagens"
    id = chave()
    cliente_id = Column(ForeignKey("clientes.id"), nullable=False)
    pedido_id = Column(Integer)
    autor = Column(String(20), nullable=False)  # cliente, loja ou motoboy
    texto = Column(String(500), nullable=False)
    lida_loja = Column(Boolean, default=False)
    criado_em = Column(DateTime(timezone=True), default=agora)
