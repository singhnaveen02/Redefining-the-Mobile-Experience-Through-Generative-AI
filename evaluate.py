"""Measure page Recall@5 through the same PDF indexer and retriever as the app."""
import argparse
import json
from pathlib import Path
from statistics import mean

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from socbiz.retrieval import index_pdf, search
from socbiz.store import Base


def main():
    examples = Path(__file__).parent / "examples"
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, default=examples / "studio-handbook.pdf")
    parser.add_argument("--labels", type=Path, default=examples / "questions.json")
    args = parser.parse_args()
    cases = json.loads(args.labels.read_text(encoding="utf-8"))
    if not cases:
        parser.error("Provide at least one labeled question.")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    recalls = []
    with Session(engine) as db:
        doc = index_pdf(db, args.pdf.name, args.pdf.read_bytes())
        for case in cases:
            relevant = set(case["relevant_pages"])
            if not relevant or not relevant <= set(range(1, doc.pages + 1)):
                parser.error("Each question needs valid one-based relevant page numbers.")
            hits = search(db, case["question"], doc.id)
            pages = [hit["page"] for hit in hits]
            recall = len(relevant.intersection(pages)) / len(relevant)
            recalls.append(recall)
            print(f"{recall:.0%}  {case['question']}  pages={pages}")
    print(f"Macro page Recall@5: {mean(recalls):.1%} ({len(recalls)} questions)")


if __name__ == "__main__":
    main()
