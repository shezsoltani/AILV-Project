import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@db:5432/aildb")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

# FastAPI can reuse a thread for multiple in-flight requests.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

JobSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
