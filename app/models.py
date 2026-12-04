from sqlalchemy import String, Text, ForeignKey, UniqueConstraint, DateTime, func, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector
from app.db import Base
class Role(Base):
    __tablename__='user_role_master'; __table_args__={'schema':'users'}
    id: Mapped[int]=mapped_column(primary_key=True)
    role_name: Mapped[str]=mapped_column(String(30),unique=True)
    description: Mapped[str]=mapped_column(Text,default='')
class User(Base):
    __tablename__='user_details'; __table_args__={'schema':'users'}
    id: Mapped[int]=mapped_column(primary_key=True)
    username: Mapped[str]=mapped_column(String(80),unique=True)
    email: Mapped[str]=mapped_column(String(254),unique=True)
    password_hash: Mapped[str]=mapped_column(Text)
    mobileno: Mapped[str|None]=mapped_column(String(30))
    otherdetails: Mapped[dict]=mapped_column(JSONB,default=dict)
    role_id: Mapped[int]=mapped_column(ForeignKey('users.user_role_master.id'))
class Department(Base):
    __tablename__='department_master'; __table_args__={'schema':'documents'}
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(100),unique=True)
    description: Mapped[str]=mapped_column(Text,default='')
    created_by: Mapped[int]=mapped_column(ForeignKey('users.user_details.id'))
class Membership(Base):
    __tablename__='department_membership'; __table_args__={'schema':'documents'}
    user_id: Mapped[int]=mapped_column(ForeignKey('users.user_details.id'),primary_key=True)
    dept_id: Mapped[int]=mapped_column(ForeignKey('documents.department_master.id'),primary_key=True)
class Document(Base):
    __tablename__='document_details'; __table_args__={'schema':'documents'}
    id: Mapped[int]=mapped_column(primary_key=True)
    file_name: Mapped[str]=mapped_column(Text)
    file_format: Mapped[str]=mapped_column(String(10))
    storage_key: Mapped[str]=mapped_column(Text,unique=True)
    uploaded_by: Mapped[int]=mapped_column(ForeignKey('users.user_details.id'))
    dept_id: Mapped[int]=mapped_column(ForeignKey('documents.department_master.id'))
    status: Mapped[str]=mapped_column(String(20),default='pending')
    error_message: Mapped[str|None]=mapped_column(Text)
    created_at=mapped_column(DateTime(timezone=True),server_default=func.now())
class Chunk(Base):
    __tablename__='document_vector'; __table_args__=(UniqueConstraint('document_id','chunk_index'),{'schema':'documents'})
    id: Mapped[int]=mapped_column(primary_key=True)
    document_id: Mapped[int]=mapped_column(ForeignKey('documents.document_details.id',ondelete='CASCADE'),index=True)
    chunk_index: Mapped[int]=mapped_column(Integer)
    chunk_text: Mapped[str]=mapped_column(Text)
    embed_data=mapped_column(Vector(3072),nullable=False)
    meta_data: Mapped[dict]=mapped_column(JSONB,default=dict)
class ChatPage(Base):
    __tablename__='chat_page'; __table_args__={'schema':'chat'}
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.user_details.id'),index=True)
    title: Mapped[str]=mapped_column(String(150))
    mode: Mapped[str]=mapped_column(String(10))
    dept_id: Mapped[int|None]=mapped_column(ForeignKey('documents.department_master.id'))
    created_at=mapped_column(DateTime(timezone=True),server_default=func.now())
class ChatDetail(Base):
    __tablename__='chat_details'; __table_args__={'schema':'chat'}
    id: Mapped[int]=mapped_column(primary_key=True)
    page_id: Mapped[int]=mapped_column(ForeignKey('chat.chat_page.id',ondelete='CASCADE'),index=True)
    user_question: Mapped[str]=mapped_column(Text)
    response: Mapped[str]=mapped_column(Text)
    sources: Mapped[list]=mapped_column(JSONB,default=list)
    created_at=mapped_column(DateTime(timezone=True),server_default=func.now())
