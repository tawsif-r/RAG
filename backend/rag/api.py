from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import asdict
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Header, Request, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from rag import pipeline
from rag.config import Settings
from rag.embeddings import Embedder, EmbedderFactory, GeminiEmbedder
from rag.errors import NotFoundError, RagError
from rag.ingest import Library
from rag.providers import Provider, default_providers
from rag.registry import Box, Registry
from rag.store import VectorStore

log = logging.getLogger("rag")

LOCAL_HOSTS = ["localhost", "127.0.0.1", "testserver"]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Key = Annotated[str | None, Header()]


class BoxBody(BaseModel):
    name: Name


class ProviderBody(BaseModel):
    provider: str


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatBody(BaseModel):
    provider: str
    model: str = Field(min_length=1, max_length=200)
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    history: list[Turn] = Field(default_factory=list, max_length=40)


class HealthResponse(BaseModel):
    status: str
    boxes: int


class RetrieveBody(BaseModel):
    company_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    language: str | None = Field(default=None, max_length=16)
    top_k: int | None = Field(default=None, ge=1, le=20)


class RetrieveResponse(BaseModel):
    success: bool
    context: str
    sources: list[str]
    scores: list[float]


def sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(
    settings: Settings | None = None,
    embedder_factory: EmbedderFactory = GeminiEmbedder,
    providers: dict[str, Provider] | None = None,
) -> FastAPI:
    settings = settings or Settings.load()
    providers = providers or default_providers(settings)
    registry = Registry(settings.storage_dir / "registry.sqlite3")
    store = VectorStore(settings.storage_dir / "chroma")
    library = Library(registry, store, settings.storage_dir / "boxes")

    app = FastAPI(title="RAG")

    @app.middleware("http")
    async def local_origin_only(request: Request, call_next):
        # Stops other websites open in the browser from calling this server.
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Origin not allowed."}, status_code=403)
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)

    @app.exception_handler(RagError)
    async def rag_error(request: Request, error: RagError):
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    def get_provider(provider_id: str) -> Provider:
        if provider_id not in providers:
            raise NotFoundError("Unknown provider.")
        return providers[provider_id]

    def provider_key(provider: Provider, header: str | None) -> str | None:
        if header:
            return header
        return settings.gemini_api_key if provider.id == "gemini" else None

    def embedder_for(box: Box, header: str | None) -> Embedder:
        return embedder_factory(
            box.embedding_model, box.embedding_dim, header or settings.gemini_api_key
        )

    @app.get("/api/health", response_model=HealthResponse, summary="Health check")
    def health():
        return HealthResponse(status="ok", boxes=len(registry.list_boxes()))

    @app.get("/api/config")
    def config():
        return {
            "has_env_gemini_key": bool(settings.gemini_api_key),
            "providers": [
                {
                    "id": p.id,
                    "label": p.label,
                    "needs_key": p.needs_key,
                    "preferred_model": p.preferred_model,
                }
                for p in providers.values()
            ],
        }

    @app.post("/api/models")
    def models(body: ProviderBody, x_provider_key: Key = None):
        provider = get_provider(body.provider)
        return {"models": provider.list_models(provider_key(provider, x_provider_key))}

    @app.get("/api/boxes")
    def list_boxes():
        return [asdict(box) for box in registry.list_boxes()]

    @app.post("/api/boxes", status_code=201)
    def create_box(body: BoxBody):
        box = registry.create_box(
            body.name,
            embedding_model=settings.embedding_model,
            embedding_dim=settings.embedding_dim,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        return asdict(box)

    @app.patch("/api/boxes/{box_id}")
    def rename_box(box_id: str, body: BoxBody):
        return asdict(registry.rename_box(box_id, body.name))

    @app.delete("/api/boxes/{box_id}", status_code=204)
    def delete_box(box_id: str):
        library.delete_box(box_id)

    @app.get("/api/boxes/{box_id}/documents")
    def list_documents(box_id: str):
        registry.get_box(box_id)
        return [asdict(d) for d in registry.list_documents(box_id)]

    @app.post("/api/boxes/{box_id}/documents")
    def upload_document(box_id: str, file: UploadFile, x_gemini_key: Key = None):
        box = registry.get_box(box_id)
        data = file.file.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            limit = settings.max_upload_bytes // (1024 * 1024)
            return JSONResponse({"detail": f"File is larger than {limit} MB."}, status_code=413)
        embedder = embedder_for(box, x_gemini_key)
        return asdict(library.add_document(box_id, file.filename or "", data, embedder))

    @app.delete("/api/boxes/{box_id}/documents/{doc_id}", status_code=204)
    def delete_document(box_id: str, doc_id: str):
        library.delete_document(box_id, doc_id)

    @app.post("/api/retrieve", response_model=RetrieveResponse, summary="Retrieve context for a company")
    def retrieve_context(body: RetrieveBody, x_gemini_key: Key = None):
        box = registry.get_box(body.company_id)
        if not box.chunk_count:
            return RetrieveResponse(success=True, context="", sources=[], scores=[])
        hits = pipeline.retrieve(
            store,
            embedder_for(box, x_gemini_key),
            box.id,
            body.query,
            [],
            body.top_k or settings.top_k,
            settings.min_score,
        )
        return RetrieveResponse(
            success=True,
            context="\n\n".join(hit.text for hit in hits),
            sources=list(dict.fromkeys(hit.filename for hit in hits)),
            scores=[round(hit.score, 4) for hit in hits],
        )

    @app.post("/api/boxes/{box_id}/chat")
    def chat(box_id: str, body: ChatBody, x_gemini_key: Key = None, x_provider_key: Key = None):
        box = registry.get_box(box_id)
        provider = get_provider(body.provider)
        key = provider_key(provider, x_provider_key)
        history = [turn.model_dump() for turn in body.history]
        hits = []
        if box.chunk_count:
            hits = pipeline.retrieve(
                store, embedder_for(box, x_gemini_key), box_id, body.question, history,
                settings.top_k, settings.min_score,
            )

        def events() -> Iterator[str]:
            yield sse("sources", pipeline.source_dicts(hits))
            try:
                if not box.chunk_count:
                    yield sse("delta", "This bottle has no documents yet. Add some files first.")
                else:
                    messages = pipeline.build_messages(body.question, hits, history)
                    for text in provider.stream(body.model, pipeline.SYSTEM_PROMPT, messages, key):
                        yield sse("delta", text)
            except RagError as error:
                yield sse("error", str(error))
            except Exception as error:  # type only: the message could contain request data
                log.error("chat failed: %s", type(error).__name__)
                yield sse("error", "Something went wrong while answering.")
            yield sse("done", None)

        return StreamingResponse(events(), media_type="text/event-stream")

    if settings.frontend_dist.is_dir():  # built UI; during development Vite serves it instead
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="ui")

    return app
