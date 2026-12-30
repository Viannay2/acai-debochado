from getpass import getpass
from auth import gerar_hash
from database import SessionLocal, Base, engine
from models import Usuario

Base.metadata.create_all(bind=engine)
db = SessionLocal()
db.add(Usuario(nome=input("Nome: "), login=input("Login: "),
               senha_hash=gerar_hash(getpass("Senha: ")), papel="admin"))
db.commit()
print("Administrador criado!")