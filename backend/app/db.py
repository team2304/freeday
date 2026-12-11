from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import get_settings
from app.localpg import add_local_libpq

add_local_libpq()


class Base(DeclarativeBase):
    # Predictable constraint names, so later migrations can refer to them.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


def normalize_url(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// URLs; we always want the psycopg 3 driver."""
    scheme, separator, rest = url.partition("://")
    if scheme in ("postgres", "postgresql"):
        scheme = "postgresql+psycopg"
    return f"{scheme}{separator}{rest}"


@lru_cache
def get_engine() -> Engine:
    # pool_pre_ping: Neon sleeps, so check a pooled connection is alive before using it.
    return create_engine(normalize_url(get_settings().database_url), pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """One session per request. Nothing connects until the first query."""
    with Session(get_engine()) as session:
        yield session
