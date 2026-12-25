"""Database engine and sessions. DATABASE_URL picks SQLite (local) or Postgres (deployed)."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def normalize_database_url(database_url):
    """Make Postgres URLs use the psycopg 3 driver. Railway gives "postgresql://" (some hosts "postgres://")."""
    for prefix in ("postgres://", "postgresql://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url[len(prefix):]
    return database_url


def make_engine(database_url):
    database_url = normalize_database_url(database_url)
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    # pool_pre_ping tests each pooled connection before use, so a connection the
    # database closed while idle is replaced instead of failing a request.
    # hide_parameters: a database error is logged with its values, and ours are names, phones and keys.
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, hide_parameters=True)


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine):
    from app import models  # noqa: F401  (registers the tables on Base)
    Base.metadata.create_all(engine)
