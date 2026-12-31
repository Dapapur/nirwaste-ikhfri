import os
from collections.abc import Iterator

from dotenv import dotenv_values
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr
    db_connect_timeout_seconds: int = 2

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        url = make_url(value.get_secret_value())
        if url.drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        if not all((url.host, url.database, url.username, url.password)):
            raise ValueError(
                "DATABASE_URL must include host, database, user and password"
            )
        return value

    @field_validator("db_connect_timeout_seconds")
    @classmethod
    def validate_timeout(cls, value: int) -> int:
        if not 1 <= value <= 10:
            raise ValueError("DB_CONNECT_TIMEOUT_SECONDS must be between 1 and 10")
        return value


def build_engine(url: str, timeout: int = 2) -> Engine:
    return create_engine(
        url,
        connect_args={"connect_timeout": timeout},
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
        pool_timeout=3,
    )


def load_settings() -> DatabaseSettings:
    file_values = dotenv_values(".env")
    environment = {**file_values, **os.environ}
    values = {
        "database_url": environment.get("DATABASE_URL"),
        "db_connect_timeout_seconds": environment.get("DB_CONNECT_TIMEOUT_SECONDS", 2),
    }
    return DatabaseSettings.model_validate(values)


settings = load_settings()
engine = build_engine(
    settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def check_database() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
