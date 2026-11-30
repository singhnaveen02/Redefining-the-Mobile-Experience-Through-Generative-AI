from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from . import assistant
from .retrieval import index_pdf, search
from .store import Base, Document, Item, Session, Turn, engine

STATIC = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app):
    if assistant.MODE not in {"ollama", "demo"}:
        raise RuntimeError("ASSISTANT_MODE must be ollama or demo")
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


app = FastAPI(title="SOCBIZ", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=3000)
    utc_offset_minutes: int = Field(default=0, ge=-720, le=840)
    document_id: int | None = Field(default=None, gt=0)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/state")
def state():
    with Session() as db:
        turns = db.scalars(select(Turn).order_by(Turn.id.desc()).limit(50)).all()
        return dict(
            mode=assistant.MODE, model=assistant.MODEL if assistant.MODE == "ollama" else "Command demo",
            items=[i.public() for i in db.scalars(select(Item).order_by(Item.id.desc()))],
            documents=[dict(id=d.id, name=d.name, pages=d.pages) for d in
                       db.scalars(select(Document).order_by(Document.id.desc()))],
            history=[dict(question=t.question, answer=t.answer, sources=t.sources) for t in reversed(turns)],
        )


@app.post("/api/chat")
def send(message: Message):
    with Session.begin() as db:
        sources = []
        try:
            if message.document_id is None:
                now = datetime.now(timezone(timedelta(minutes=message.utc_offset_minutes)))
                answer = assistant.chat(db, message.text, now)
            else:
                if not db.get(Document, message.document_id):
                    raise HTTPException(404, "Document not found.")
                answer, sources = assistant.answer_pdf(message.text, search(db, message.text, message.document_id))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except assistant.ModelUnavailable as error:
            raise HTTPException(503, str(error)) from error
        db.add(Turn(question=message.text, answer=answer, sources=sources))
    return dict(answer=answer, sources=sources)


@app.post("/api/documents", status_code=201)
def upload(file: UploadFile):
    content = file.file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Maximum file size is 10 MB.")
    if b"%PDF-" not in content[:1024]:
        raise HTTPException(422, "Choose a PDF file.")
    name = Path((file.filename or "Document.pdf").replace("\\", "/")).name[:200]
    with Session.begin() as db:
        try:
            doc = index_pdf(db, name, content)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except OSError as error:
            raise HTTPException(503, "Could not load MiniLM. Check the model cache or network connection.") from error
    return dict(id=doc.id, name=doc.name, pages=doc.pages)


@app.post("/api/items/{item_id}/complete")
def complete(item_id: int):
    with Session.begin() as db:
        row = db.get(Item, item_id)
        if not row or row.kind == "preference":
            raise HTTPException(404, "Task or reminder not found.")
        row.done = True
        return row.public()
