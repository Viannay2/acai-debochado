import os
import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import models
import auth
from database import engine, SessionLocal
from routes import (categorias, produtos, configuracoes, pedidos, entregadores,
                    entregas, localizacao, recursos, horarios, fidelidade, clientes)

models.Base.metadata.create_all(bind=engine)

# Colunas novas em tabelas antigas (create_all nao altera tabela existente)
COLUNAS_NOVAS = [
    ("configuracoes", "itens_gratis", "INTEGER DEFAULT 5"),
    ("configuracoes", "preco_extra", "NUMERIC(10,2) DEFAULT 2"),
    ("produtos", "tipo", "VARCHAR(20) DEFAULT 'simples'"),
    ("produtos", "itens_gratis", "INTEGER"),
    ("produtos", "preco_extra", "NUMERIC(10,2)"),
    ("complementos", "grupo", "VARCHAR(20) DEFAULT 'acompanhamento'"),
    ("clientes", "codigo_hash", "VARCHAR(200)"),
    ("pedidos", "favorito", "BOOLEAN DEFAULT FALSE"),
    ("itens_pedido", "produto_id", "INTEGER"),
    ("itens_pedido", "complementos_ids", "VARCHAR(300)"),
    ("itens_pedido", "excluidos_ids", "VARCHAR(300)"),
    ("itens_pedido", "detalhes", "VARCHAR(600)"),
    ("configuracoes", "aceita_dinheiro", "BOOLEAN DEFAULT TRUE"),
    ("configuracoes", "aceita_pix", "BOOLEAN DEFAULT TRUE"),
    ("configuracoes", "aceita_debito_entrega", "BOOLEAN DEFAULT TRUE"),
    ("configuracoes", "aceita_credito_entrega", "BOOLEAN DEFAULT TRUE"),
    ("configuracoes", "pix_chave", "VARCHAR(100)"),
    ("configuracoes", "pix_nome", "VARCHAR(100)"),
    ("configuracoes", "pix_cidade", "VARCHAR(60)"),
    ("configuracoes", "gateway_provedor", "VARCHAR(40)"),
    ("configuracoes", "gateway_public_key", "VARCHAR(200)"),
    ("configuracoes", "gateway_secret", "VARCHAR(300)"),
    ("configuracoes", "aceita_debito_online", "BOOLEAN DEFAULT FALSE"),
    ("configuracoes", "aceita_credito_online", "BOOLEAN DEFAULT FALSE"),
    ("configuracoes", "aceita_pix_automatico", "BOOLEAN DEFAULT FALSE"),
    ("usuarios", "foto_url", "VARCHAR(300)"),
    ("usuarios", "telefone", "VARCHAR(20)"),
    ("pedidos", "gorjeta", "NUMERIC(10,2) DEFAULT 0"),
    ("pedidos", "pagamento_status", "VARCHAR(30) DEFAULT 'na_entrega'"),
    ("pedidos", "gorjeta_status", "VARCHAR(30) DEFAULT 'sem'"),
    ("configuracoes", "razao_social", "VARCHAR(150)"),
    ("configuracoes", "cnpj", "VARCHAR(18)"),
    ("configuracoes", "mostrar_cnpj", "BOOLEAN DEFAULT FALSE"),
    ("configuracoes", "endereco_rua", "VARCHAR(150)"),
    ("configuracoes", "endereco_numero", "VARCHAR(20)"),
    ("configuracoes", "endereco_bairro", "VARCHAR(80)"),
    ("configuracoes", "endereco_cidade", "VARCHAR(80)"),
    ("configuracoes", "endereco_uf", "VARCHAR(2)"),
    ("configuracoes", "endereco_cep", "VARCHAR(9)"),
    ("configuracoes", "telefone_loja", "VARCHAR(20)"),
    ("configuracoes", "email_loja", "VARCHAR(120)"),
    ("configuracoes", "pausada", "BOOLEAN DEFAULT FALSE"),
    ("configuracoes", "aviso_pausa", "VARCHAR(200)"),
    ("configuracoes", "tempo_estimado_min", "INTEGER DEFAULT 40"),
    ("banners", "pausado", "BOOLEAN DEFAULT FALSE"),
    ("pedidos", "saiu_em", "TIMESTAMP WITH TIME ZONE"),
    ("configuracoes", "tempo_manual_min", "INTEGER"),
    ("configuracoes", "tempo_manual_em", "TIMESTAMP WITH TIME ZONE"),
    ("produtos", "canal", "VARCHAR(20) DEFAULT 'ambos'"),
    ("pedidos", "canal", "VARCHAR(20) DEFAULT 'delivery'"),
    ("pedidos", "identificacao", "VARCHAR(80)"),
    ("pedidos", "troco_para", "NUMERIC(10,2)"),
    ("configuracoes", "largura_impressora", "INTEGER DEFAULT 80"),
]

def migrar_colunas():
    with engine.begin() as con:
        for tabela, coluna, tipo in COLUNAS_NOVAS:
            if engine.dialect.name == "postgresql":
                con.exec_driver_sql(
                    f'ALTER TABLE "{tabela}" ADD COLUMN IF NOT EXISTS "{coluna}" {tipo}')
            else:
                existentes = [r[1] for r in con.exec_driver_sql(
                    f'PRAGMA table_info("{tabela}")')]
                if existentes and coluna not in existentes:
                    con.exec_driver_sql(
                        f'ALTER TABLE "{tabela}" ADD COLUMN "{coluna}" {tipo}')
        if engine.dialect.name == "postgresql":
            con.exec_driver_sql(
                'ALTER TABLE "itens_pedido" ALTER COLUMN "complementos" TYPE VARCHAR(600)')

migrar_colunas()

def preparar_banco():
    # No Supabase, bloqueia o acesso às tabelas pela API pública
    if engine.dialect.name == "postgresql":
        with engine.begin() as con:
            for tabela in models.Base.metadata.sorted_tables:
                con.exec_driver_sql(f'ALTER TABLE "{tabela.name}" ENABLE ROW LEVEL SECURITY')
    # O login e a senha do administrador seguem as variáveis do Render
    login = os.getenv("ADMIN_LOGIN", "").strip()
    senha = os.getenv("ADMIN_SENHA", "").strip()
    if login and senha:
        with SessionLocal() as db:
            u = db.query(models.Usuario).filter_by(login=login).first()
            if not u:
                u = models.Usuario(nome="Administrador", login=login, papel="admin")
                db.add(u)
            if u.papel == "admin":
                u.senha_hash = auth.gerar_hash(senha)
                u.ativo = True
                db.commit()

preparar_banco()

app = FastAPI(title="Açaí Delivery")

# rota: (máximo de envios, período em segundos)
LIMITES = {"/login": (5, 300), "/pedidos": (5, 600), "/placar": (10, 600),
           "/cliente/acesso": (5, 300)}
envios = {}

@app.middleware("http")
async def limitar(request: Request, seguir):
    rota = request.url.path.rstrip("/")
    if request.method == "POST" and rota in LIMITES:
        maximo, periodo = LIMITES[rota]
        chave = (request.client.host, rota)
        agora = time.monotonic()
        recentes = [t for t in envios.get(chave, []) if agora - t < periodo]
        if len(recentes) >= maximo:
            return JSONResponse(
                {"detail": "Muitas tentativas. Aguarde alguns minutos."}, 429)
        envios[chave] = recentes + [agora]
    return await seguir(request)

os.makedirs("fotos", exist_ok=True)
app.mount("/fotos", StaticFiles(directory="fotos"), name="fotos")

for m in (auth, categorias, produtos, configuracoes, pedidos, entregadores,
          entregas, localizacao, recursos, horarios, fidelidade, clientes):
    app.include_router(m.router)

app.mount("/app", StaticFiles(directory="../frontend", html=True), name="app")
