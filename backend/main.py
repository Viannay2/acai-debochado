import os
import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import models
import auth
from database import engine, SessionLocal
from routes import (categorias, produtos, configuracoes, pedidos, entregadores,
                    entregas, localizacao, recursos, horarios, fidelidade)

models.Base.metadata.create_all(bind=engine)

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
LIMITES = {"/login": (5, 300), "/pedidos": (5, 600), "/placar": (10, 600)}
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
          entregas, localizacao, recursos, horarios, fidelidade):
    app.include_router(m.router)

app.mount("/app", StaticFiles(directory="../frontend", html=True), name="app")
