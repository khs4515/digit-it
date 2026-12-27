"""SQLAlchemy database engine and session management for MySQL 8.0+ and SQLite."""
import ssl
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

db_url = make_url(settings.DATABASE_URL)

connect_args = {}
engine_kwargs = {
    "pool_pre_ping": True,
    "future": True,
}

if settings.is_mysql:
    # MySQL 8.0+ production settings (utf8mb4, connection recycling)
    connect_args["charset"] = "utf8mb4"
    engine_kwargs["pool_recycle"] = 3600
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    engine_kwargs["connect_args"] = connect_args
    if settings.DB_SSL:
        # Managed providers such as TiDB Cloud require TLS on every connection.
        context = ssl.create_default_context(cafile=settings.DB_SSL_CA or None)
        if not settings.DB_SSL_VERIFY:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        connect_args["ssl"] = context
elif settings.is_sqlite:
    # Local preview, tests, or a SQLite file on a mounted persistent disk.
    if db_url.database and db_url.database != ":memory:":
        Path(db_url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    connect_args["check_same_thread"] = False
    connect_args["timeout"] = 30
    engine_kwargs["connect_args"] = connect_args

engine = create_engine(settings.DATABASE_URL, **engine_kwargs)

if settings.is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=30000")
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            # In-memory test databases do not support WAL.
            pass
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
