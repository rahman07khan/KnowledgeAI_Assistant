from alembic import context
from sqlalchemy import create_engine
from app.config import settings
from app.db import Base
import app.models
with create_engine(settings.sync_database_url).connect() as connection:
    context.configure(connection=connection,target_metadata=Base.metadata,include_schemas=True)
    with context.begin_transaction(): context.run_migrations()
