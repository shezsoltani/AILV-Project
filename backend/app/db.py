import os
from sqlalchemy import create_engine, event
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@db:5432/aildb")

# Ohne hide_parameters stehen Werte wie Passwort-Hashes in Fehlermeldungen und damit im Log.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, hide_parameters=True)


@event.listens_for(engine, "handle_error")
def drop_row_details(context: ExceptionContext) -> None:
    # PostgreSQL hängt unter DETAIL die betroffene Zeile an, hide_parameters erfasst das nicht.
    for error in (context.original_exception, context.sqlalchemy_exception):
        if error is not None and error.args:
            error.args = (str(error.args[0]).split("\nDETAIL:")[0], *error.args[1:])


# FastAPI can reuse a thread for multiple in-flight requests.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

JobSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Jeder laufende Job belegt eine Verbindung; sie sollen den Pool der Anfragen nicht verkleinern.
job_lock_engine = create_engine(DATABASE_URL, poolclass=NullPool, isolation_level="AUTOCOMMIT")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
