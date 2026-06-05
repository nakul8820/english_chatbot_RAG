import os
import shutil
import tempfile

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
# Lazy import of heavy RAG dependencies to avoid import errors at startup.
# We'll import RAGProvider and DocumentIngestionService inside the dependency functions.
# from providers.rag_provider import RAGProvider
# from services.document_ingestion import DocumentIngestionService

rag_router = APIRouter(prefix="/api/rag", tags=["RAG"])

# In a production app, these should be singletons or managed by dependency injection
_rag_provider = None
_ingestion_service = None


def init(provider: "RAGProvider"):
    """Register the app-level RAG provider singleton."""
    global _rag_provider, _ingestion_service
    _rag_provider = provider
    _ingestion_service = DocumentIngestionService(provider)


def get_rag_provider() -> "RAGProvider":
    """Lazily import and instantiate the RAGProvider.

    If the heavy dependencies (pandas, sklearn) are unavailable or cause
    binary incompatibility, we raise a clear HTTPException indicating that
    the RAG feature is disabled.
    """
    global _rag_provider
    if _rag_provider is None:
        try:
            from providers.rag_provider import RAGProvider as _RealRAGProvider
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"RAG provider could not be loaded: {e}")
        _rag_provider = _RealRAGProvider()
    return _rag_provider

def get_ingestion_service(provider: "RAGProvider" = Depends(get_rag_provider)) -> "DocumentIngestionService":
    """Lazily import DocumentIngestionService after a valid RAGProvider.
    This avoids importing heavy modules at module load time.
    """
    global _ingestion_service
    if _ingestion_service is None:
        from services.document_ingestion import DocumentIngestionService as _IngestionService
        _ingestion_service = _IngestionService(provider)
    return _ingestion_service

@rag_router.post("/ingest")
async def ingest_document(
    file: UploadFile = File(...),
    strategy: str = Form("recursive"),
    chunk_size: int = Form(1000),
    chunk_overlap: int = Form(200),
    ingestion_svc = Depends(get_ingestion_service)
):
    """
    Upload a document (TXT, PDF, DOCX) and ingest it into the RAG vector database.
    Strategies: 'recursive', 'fixed', 'paragraph'
    """
    allowed_extensions = ["txt", "pdf", "docx"]
    ext = file.filename.split(".")[-1].lower() if file.filename else ""
    if ext not in allowed_extensions:
        raise HTTPException(status_code=400, detail=f"Unsupported file format. Allowed: {allowed_extensions}")

    # Save temp file
    suffix = f".{ext}" if ext else ""
    fd, temp_path = tempfile.mkstemp(prefix="rag_upload_", suffix=suffix)
    with os.fdopen(fd, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

        # After initializing RAG, ingest Mirwah brand compendium if present
        try:
            import os
            compendium_path = os.path.join(PROJECT_ROOT, 'Mirwah_Jewels_Brand_Compendium.docx')
            if os.path.isfile(compendium_path):
                # Use ingestion service to process the document
                ingestion_svc = DocumentIngestionService(rag)
                chunks_added = ingestion_svc.process_and_ingest(
                    file_path=compendium_path,
                    filename='Mirwah_Jewels_Brand_Compendium.docx',
                    strategy='recursive',
                    chunk_size=1000,
                    chunk_overlap=200,
                )
                print(f"Ingested {chunks_added} chunks from Mirwah brand compendium.")
        except Exception as e:
            print(f"Failed to ingest Mirwah brand compendium: {e}")

    try:
        chunks_added = ingestion_svc.process_and_ingest(
            file_path=temp_path,
            filename=file.filename,
            strategy=strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )
        return {"status": "success", "message": f"Ingested {chunks_added} chunks using '{strategy}' strategy."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@rag_router.get("/status")
def get_rag_status(provider: "RAGProvider" = Depends(get_rag_provider)):
    """Check the status of the RAG knowledge base."""
    return provider.get_status()


@rag_router.get("/query")
def query_rag(q: str, top_k: int = 3, provider: "RAGProvider" = Depends(get_rag_provider)):
    """Search the RAG knowledge base directly."""
    if not q.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    top_k = max(1, min(top_k, 10))
    return {"query": q, "results": provider.search(q, top_k=top_k)}

@rag_router.delete("/clear")
def clear_rag_database(provider: "RAGProvider" = Depends(get_rag_provider)):
    """Clear all documents from the RAG knowledge base."""
    provider.clear_database()
    return {"status": "success", "message": "Knowledge base cleared."}
