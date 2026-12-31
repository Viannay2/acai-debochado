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
    horario = Column(String(200))  # texto livre; grade fica em /horarios
    # Cadastro da empresa (nome_loja = nome fantasia, whatsapp já existe)
    razao_social = Column(String(150))
    cnpj = Column(String(18))
    mostrar_cnpj = Column(Boolean, default=False)
    endereco_rua = Column(String(150))
    endereco_numero = Column(String(20))
    endereco_bairro = Column(String(80))
    endereco_cidade = Column(String(80))
    endereco_uf = Column(String(2))
    endereco_cep = Column(String(9))
    telefone_loja = Column(String(20))
    email_loja = Column(String(120))
    aberta = Column(Boolean, default=False)
    # Pausa operacional (atendente pode ligar/desligar no painel):
    # loja aberta, mas sem receber pedido novo por um tempo.
    pausada = Column(Boolean, default=False)
    aviso_pausa = Column(String(200))
    tempo_estimado_min = Column(Integer, default=40)
    # Ajuste manual do vendedor: tem prioridade sobre o tempo calculado
    # enquanto estiver definido (vazio = automático, pela média real).
    tempo_manual_min = Column(Integer)
    largura_impressora = Column(Integer, default=80)  # térmica 58 ou 80mm
    tempo_manual_em = Column(DateTime(timezone=True))
    # Montar açaí: quantos acompanhamentos vão grátis (-1 = ilimitado)
    # e quanto custa cada item extra além do limite.
    itens_gratis = Column(Integer, default=5)
    preco_extra = Column(Numeric(10, 2), default=2)
    # Pagamentos aceitos (loja liga/desliga nas Configurações)
    aceita_dinheiro = Column(Boolean, default=True)
    aceita_pix = Column(Boolean, default=True)
    aceita_debito_entrega = Column(Boolean, default=True)
    aceita_credito_entrega = Column(Boolean, default=True)
    # Pix gerado na hora (BR Code com o valor do pedido)
    pix_chave = Column(String(100))
    pix_nome = Column(String(100))
    pix_cidade = Column(String(60))
    # Gateway futuro (cartão online / Pix automático). O segredo fica só
    # no servidor: nunca vai p/ frontend nem rota pública/admin.
    gateway_provedor = Column(String(40))
    gateway_public_key = Column(String(200))
    gateway_secret = Column(String(300))
    aceita_debito_online = Column(Boolean, default=False)
    aceita_credito_online = Column(Boolean, default=False)
    aceita_pix_automatico = Column(Boolean, default=False)

class Usuario(Base):  # dono, atendente e entregadores
    __tablename__ = "usuarios"
    id = chave()
    nome = Column(String(100), nullable=False)
    login = Column(String(50), unique=True, nullable=False)
    senha_hash = Column(String(200), nullable=False)
    papel = Column(String(20), nullable=False)  # admin, atendente ou entregador
    ativo = Column(Boolean, default=True)
    foto_url = Column(String(300))     # foto do motoboy p/ o cliente
    telefone = Column(String(20))      # só aparece p/ cliente em entrega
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
    # Onde vende: delivery, presencial ou ambos (ex.: Coca de vidro só
    # presencial, não vai na bag). Existentes nascem "ambos".
    canal = Column(String(20), default="ambos")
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
    canal = Column(String(20), default="delivery")  # delivery ou presencial
    identificacao = Column(String(80))  # PDV: nome do cliente ou mesa
    troco_para = Column(Numeric(10, 2))  # dinheiro: troco p/ quanto
    observacao = Column(String(300))
    status = Column(String(20), default="recebido")
    favorito = Column(Boolean, default=False)
    gorjeta = Column(Numeric(10, 2), default=0)  # gorjeta do motoboy
    # na_entrega | aguardando_pix | cliente_diz_pago | confirmado
    pagamento_status = Column(String(30), default="na_entrega")
    # sem | na_entrega | aguardando_pix | cliente_diz_pago | confirmado
    gorjeta_status = Column(String(30), default="sem")
    criado_em = Column(DateTime(timezone=True), default=agora)
    saiu_em = Column(DateTime(timezone=True))  # carimbo ao sair p/ entrega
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

class RegistroOperacao(Base):  # quem pausou/reativou o quê no painel
    __tablename__ = "registros_operacao"
    id = chave()
    usuario_id = Column(Integer)
    usuario_nome = Column(String(100))
    acao = Column(String(60), nullable=False)
    detalhe = Column(String(200))
    criado_em = Column(DateTime(timezone=True), default=agora)

class Mensagem(Base):  # conversa cliente <-> loja (e motoboy no pedido)
    __tablename__ = "mensagens"
    id = chave()
    cliente_id = Column(ForeignKey("clientes.id"), nullable=False)
    pedido_id = Column(Integer)
    autor = Column(String(20), nullable=False)  # cliente, loja ou motoboy
    texto = Column(String(500), nullable=False)
    lida_loja = Column(Boolean, default=False)
    criado_em = Column(DateTime(timezone=True), default=agora)
