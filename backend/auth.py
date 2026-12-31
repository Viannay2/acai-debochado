import hashlib, hmac, os, secrets
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from database import SessionLocal
from models import Usuario

SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
router = APIRouter()
bearer = HTTPBearer()

def gerar_hash(senha, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.scrypt(senha.encode(), salt=salt.encode(), n=2**14, r=8, p=1)
    return f"{salt}${h.hex()}"

def senha_correta(senha, salvo):
    salt = salvo.split("$")[0]
    return hmac.compare_digest(gerar_hash(senha, salt), salvo)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Login(BaseModel):
    login: str
    senha: str

@router.post("/login")
def entrar(dados: Login, db=Depends(get_db)):
    u = db.query(Usuario).filter_by(login=dados.login, ativo=True).first()
    if not u or not senha_correta(dados.senha, u.senha_hash):
        raise HTTPException(401, "Login ou senha incorretos")
    validade = datetime.now(timezone.utc) + timedelta(hours=12)
    token = jwt.encode({"sub": str(u.id), "exp": validade}, SECRET_KEY, algorithm="HS256")
    return {"token": token, "papel": u.papel}

def usuario_atual(c: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(get_db)):
    try:
        dados = jwt.decode(c.credentials, SECRET_KEY, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Faça login novamente")
    u = db.get(Usuario, int(dados["sub"]))
    if not u or not u.ativo:
        raise HTTPException(401, "Acesso desativado")
    return u

def somente_admin(u=Depends(usuario_atual)):
    if u.papel != "admin":
        raise HTTPException(403, "Acesso restrito")
    return u

def somente_loja(u=Depends(usuario_atual)):
    # admin (dono) e atendente (recebe pedidos, sem editar cardápio/configurações)
    if u.papel not in ("admin", "atendente"):
        raise HTTPException(403, "Acesso restrito")
    return u
