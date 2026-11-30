import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Boolean, ForeignKey, Integer, JSON, LargeBinary, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent
database_url = os.getenv("DATABASE_URL")
if not database_url:
    (ROOT / "data").mkdir(exist_ok=True)
    database_url = f"sqlite:///{(ROOT / 'data' / 'socbiz.db').as_posix()}"
engine = create_engine(database_url, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(500))
    due: Mapped[str | None] = mapped_column(String(40))
    done: Mapped[bool] = mapped_column(Boolean, default=False)

    def public(self):
        return dict(id=self.id, kind=self.kind, title=self.title, due=self.due, done=self.done)


class Turn(Base):
    __tablename__ = "turns"
    id: Mapped[int] = mapped_column(primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(JSON, default=list)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    pages: Mapped[int] = mapped_column(Integer)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    vector: Mapped[bytes] = mapped_column(LargeBinary)
