from alembic import op
from app.db import Base
import app.models
revision='0001'
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    for schema in ('users','documents','chat'): op.execute(f'CREATE SCHEMA IF NOT EXISTS {schema}')
    Base.metadata.create_all(op.get_bind())
    op.execute("INSERT INTO users.user_role_master (role_name,description) VALUES ('admin','Administrator'),('manager','Document manager'),('employee','Chat user')")
def downgrade():
    Base.metadata.drop_all(op.get_bind())
