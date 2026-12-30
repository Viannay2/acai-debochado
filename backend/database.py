import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()
url = os.getenv("DATABASE_URL") or "sqlite:///./acai.db"
url = url.replace("postgresql://", "postgresql+psycopg://", 1)

args = {"check_same_thread": False} if url.startswith("sqlite") else {}
engine = create_engine(url, connect_args=args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()
