from contextlib import nullcontext

from alembic import context
from app.db import get_engine
from app.models import Base

given = context.config.attributes.get("connection")  # a restore migrates a database other than the current one
with nullcontext(given) if given else get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
