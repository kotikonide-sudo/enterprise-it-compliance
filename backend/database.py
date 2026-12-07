from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from config import settings

IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")
if IS_SQLITE and settings.DATABASE_URL in ("sqlite://", "sqlite:///:memory:"):
    # In-memory (tests): every session must share the one connection or the tables vanish
    from sqlalchemy.pool import StaticPool
    engine_kwargs = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
elif IS_SQLITE:
    # File database: a connection per thread; writers wait on the lock instead of failing immediately
    engine_kwargs = {"connect_args": {"check_same_thread": False, "timeout": 30}}
else:
    engine_kwargs = {"pool_size": 20, "max_overflow": 30, "pool_pre_ping": True, "pool_recycle": 3600}

engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.ENVIRONMENT == "development",
    **engine_kwargs
)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):
        # WAL lets the console read while agents write
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
