from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

import src.db.assistant_models  # noqa: F401  (bảng của Trợ lý)
import src.db.models  # noqa: F401  (đăng ký bảng vào metadata)
from src.config import get_settings
from src.db.base import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run_migrations_online() -> None:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
