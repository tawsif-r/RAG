"""Evaluate retrieval and grounded answer generation. Calls Gemini when run.

Usage:
    python eval/run_eval.py                 # original alice.jsonl retrieval check
    python eval/run_eval.py --suite company # Phase A retrieval + answer baseline
"""

from __future__ import annotations

import argparse
import io
import json
import tempfile
from pathlib import Path

from openpyxl import Workbook

from rag import pipeline
from rag.config import REPO_ROOT, Settings
from rag.embeddings import GeminiEmbedder
from rag.errors import RagError, scrub
from rag.ingest import Library
from rag.providers.gemini import GeminiProvider
from rag.registry import Registry
from rag.store import VectorStore

BOOK = REPO_ROOT / "data" / "books" / "alice_in_wonderland.md"
CUSTOMER_CARE = REPO_ROOT / "data" / "customer_care.md"

_NO_ANSWER_MARKERS = (
    "could not find",
    "not found",
    "don't have",
    "do not have",
    "no information",
    "not mentioned",
    "not provided",
    "unavailable",
    "couldn't find",
    "খুঁজে পাওয়া যায়নি",
    "নেই",
)


def normalise(text: str) -> str:
    return " ".join(text.replace("-", " ").split()).lower()


def _synthetic_csv_bytes() -> bytes:
    return (
        "SKU,Product,Price_BDT,Stock\n"
        "SKU-101,Wireless Mouse,1250,In Stock\n"
        "SKU-202,Mechanical Keyboard,4500,Out of Stock\n"
    ).encode("utf-8")


def _synthetic_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "Warranty"
    ws1.append(["Category", "Warranty_Months"])
    ws1.append(["Electronics", 12])
    ws1.append(["Accessories", 6])

    ws2 = wb.create_sheet("Pricing")
    ws2.append(["SKU", "Special_Price_BDT"])
    ws2.append(["SKU-101", 1100])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def run_alice(settings: Settings, embedder: GeminiEmbedder) -> None:
    cases = [json.loads(line) for line in (REPO_ROOT / "eval" / "alice.jsonl").read_text().splitlines()]
    book = BOOK.read_bytes()
    for case in cases:
        assert normalise(case["expect"]) in normalise(book.decode()), case["expect"]

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        registry, store = Registry(root / "registry.sqlite3"), VectorStore(root / "chroma")
        library = Library(registry, store, root / "boxes")
        box = registry.create_box(
            "eval", embedding_model=settings.embedding_model, embedding_dim=settings.embedding_dim,
            chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap,
        )
        document = library.add_document(box.id, BOOK.name, book, embedder)
        if document.status != "ready":
            raise SystemExit(document.error)
        print(f"Indexed {document.chunk_count} chunks.")

        ranks = []
        for case in cases:
            hits = pipeline.retrieve(store, embedder, box.id, case["question"], [], settings.top_k)
            rank = next(
                (n for n, h in enumerate(hits, 1) if normalise(case["expect"]) in normalise(h.text)), None
            )
            ranks.append(rank)
            print(f"  {'hit @' + str(rank) if rank else 'MISS ':7} {case['question']}")

    found = [r for r in ranks if r]
    print(f"\nTop {settings.top_k}: {len(found)}/{len(cases)}   first place: {found.count(1)}/{len(cases)}")


def run_company(settings: Settings, embedder: GeminiEmbedder, model: str, output_path: Path | None) -> None:
    cases = [
        json.loads(line)
        for line in (REPO_ROOT / "eval" / "company_eval.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    provider = GeminiProvider()

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        registry, store = Registry(root / "registry.sqlite3"), VectorStore(root / "chroma")
        library = Library(registry, store, root / "boxes")
        box = registry.create_box(
            "eval-company-synthetic",
            embedding_model=settings.embedding_model,
            embedding_dim=settings.embedding_dim,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        docs = [
            (CUSTOMER_CARE.name, CUSTOMER_CARE.read_bytes()),
            ("synthetic_catalog.csv", _synthetic_csv_bytes()),
            ("synthetic_policies.xlsx", _synthetic_xlsx_bytes()),
        ]
        for fname, raw in docs:
            doc = library.add_document(box.id, fname, raw, embedder)
            if doc.status != "ready":
                raise SystemExit(f"Failed indexing {fname}: {doc.error}")
            print(f"Indexed {fname}: {doc.chunk_count} chunks")

        retrieval_hits = 0
        answer_passes = 0
        answer_failures = 0
        no_answer_total = 0
        no_answer_passes = 0
        empty_retrievals = 0
        api_errors = 0
        records: list[dict] = []

        for case in cases:
            api_error: str | None = None
            hits = []
            try:
                hits = pipeline.retrieve(
                    store, embedder, box.id, case["question"], [], settings.top_k, settings.min_score
                )
            except RagError as error:
                api_error = scrub(str(error), settings.gemini_api_key)

            if api_error is None and not hits:
                empty_retrievals += 1

            top_score = round(hits[0].score, 4) if hits else 0.0
            joined_ctx = normalise("\n".join(h.text for h in hits))
            expected = [normalise(e) for e in case["expect_all"]]

            ret_ok: bool | None = None
            if api_error is None:
                ret_ok = True if case["expect_no_answer"] else all(e in joined_ctx for e in expected)
                if ret_ok:
                    retrieval_hits += 1

            answer: str | None = None
            ans_ok: bool | None = None
            if api_error is None:
                messages = pipeline.build_messages(case["question"], hits, [])
                try:
                    answer = "".join(
                        provider.stream(model, pipeline.SYSTEM_PROMPT, messages, settings.gemini_api_key)
                    )
                except RagError as error:
                    api_error = scrub(str(error), settings.gemini_api_key)

            if api_error is not None:
                api_errors += 1
            elif answer is not None:
                norm_ans = normalise(answer)
                if case["expect_no_answer"]:
                    no_answer_total += 1
                    ans_ok = any(m in norm_ans for m in _NO_ANSWER_MARKERS)
                    if ans_ok:
                        no_answer_passes += 1
                else:
                    ans_ok = all(e in norm_ans for e in expected)
                if ans_ok:
                    answer_passes += 1
                else:
                    answer_failures += 1

            retrieved_items = [
                {
                    "filename": h.filename,
                    "page": h.page,
                    "sheet": h.sheet,
                    "score": round(h.score, 4),
                    "text": h.text,
                }
                for h in hits
            ]
            records.append(
                {
                    "id": case["id"],
                    "source": case["source"],
                    "category": case["category"],
                    "question": case["question"],
                    "expect_all": case["expect_all"],
                    "expect_no_answer": case["expect_no_answer"],
                    "retrieved": retrieved_items,
                    "retrieval_ok": ret_ok,
                    "answer": answer,
                    "answer_ok": ans_ok,
                    "api_error": api_error,
                }
            )

            status = "API_ERROR" if api_error else f"ret={'OK' if ret_ok else 'MISS'} ans={'OK' if ans_ok else 'FAIL'}"
            print(f"\n[{case['id']}] ({case['category']}) hits={len(hits)} top={top_score} {status}")
            print(f"  Q: {case['question']}")
            for idx, item in enumerate(retrieved_items, 1):
                loc = item["filename"]
                if item["page"]:
                    loc += f" p.{item['page']}"
                if item["sheet"]:
                    loc += f" sheet={item['sheet']}"
                print(f"  [{idx}] ({loc}, score={item['score']}): {' '.join(item['text'].split())[:160]}")
            if api_error:
                print(f"  API_ERROR: {api_error}")
            else:
                print(f"  A: {answer}")

        summary = {
            "model": model,
            "embedding_model": settings.embedding_model,
            "embedding_dim": settings.embedding_dim,
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "top_k": settings.top_k,
            "min_score": settings.min_score,
            "total_cases": len(cases),
            "retrieval_pass": retrieval_hits,
            "empty_retrievals": empty_retrievals,
            "answer_pass": answer_passes,
            "answer_fail": answer_failures,
            "no_answer_pass": no_answer_passes,
            "no_answer_total": no_answer_total,
            "api_errors": api_errors,
        }
        if output_path is not None:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                json.dumps({"summary": summary, "cases": records}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"\nSaved detailed results to: {output_path}")

        print("\n=== SUMMARY ===")
        print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["alice", "company"], default="alice")
    parser.add_argument("--model", default=GeminiProvider.preferred_model)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    settings = Settings.load()
    embedder = GeminiEmbedder(settings.embedding_model, settings.embedding_dim, settings.gemini_api_key)
    if args.suite == "alice":
        run_alice(settings, embedder)
    else:
        run_company(settings, embedder, args.model, args.output)


if __name__ == "__main__":
    main()
