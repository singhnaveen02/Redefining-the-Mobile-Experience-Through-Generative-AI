from functools import lru_cache
from io import BytesIO
import os
from threading import Lock

import faiss
import numpy as np
from pypdf import PdfReader
from sqlalchemy import select

from .store import Chunk, Document

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_encoder_lock = Lock()


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(os.getenv("SOCBIZ_MODEL_PATH") or MODEL, device="cpu")


def embed(texts):
    with _encoder_lock:
        vectors = encoder().encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return np.ascontiguousarray(vectors, dtype="float32")


def read_chunks(content):
    try:
        pdf = PdfReader(BytesIO(content))
        if pdf.is_encrypted:
            raise ValueError("Unlock this PDF before uploading it.")
        if len(pdf.pages) > 100:
            raise ValueError("Choose a PDF with 100 pages or fewer.")
        chunks = []
        for page, obj in enumerate(pdf.pages, 1):
            words = (obj.extract_text() or "").split()
            for start in range(0, len(words), 90):
                chunks.append((page, " ".join(words[start:start + 115])))
                if len(chunks) > 1000:
                    raise ValueError("This document contains too much text. Split it first.")
                if start + 115 >= len(words):
                    break
        if not chunks:
            raise ValueError("No readable text found. Apply OCR to scanned pages first.")
        return len(pdf.pages), chunks
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("This PDF could not be read.") from error


def index_pdf(db, name, content):
    pages, chunks = read_chunks(content)
    vectors = embed([text for _, text in chunks])
    doc = Document(name=name, pages=pages)
    db.add(doc)
    db.flush()
    for (page, text), vector in zip(chunks, vectors, strict=True):
        db.add(Chunk(document_id=doc.id, page=page, text=text, vector=vector.tobytes()))
    return doc


def search(db, question, document_id=None, k=5):
    query = select(Chunk, Document.name).join(Document).order_by(Chunk.id)
    if document_id is not None:
        query = query.where(Document.id == document_id)
    rows = db.execute(query).all()
    if not rows:
        return []
    matrix = np.stack([np.frombuffer(chunk.vector, np.float32) for chunk, _ in rows])
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    scores, indices = index.search(embed([question]), min(k, len(rows)))
    hits = []
    for score, idx in zip(scores[0], indices[0], strict=True):
        chunk, name = rows[int(idx)]
        hits.append(dict(document=name, document_id=chunk.document_id, page=chunk.page,
                         text=chunk.text, score=round(float(score), 4)))
    return hits
