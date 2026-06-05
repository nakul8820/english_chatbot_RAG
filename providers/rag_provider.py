import logging
import os
import chromadb
from chromadb.config import Settings
from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

class LocalEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        # This will download the model on first run and cache it locally
        self.model = SentenceTransformer(model_name)

    def __call__(self, input: Documents) -> Embeddings:
        # Generate embeddings
        embeddings = self.model.encode(input, convert_to_numpy=True).tolist()
        return embeddings


class RAGProvider:
    """
    Manages the Vector Database (ChromaDB) and handles document ingestion and searching.
    """
    def __init__(self, persist_directory: str = "./rag_db", collection_name: str = "voicebot_knowledge"):
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        
        # Initialize ChromaDB client (local persistent)
        os.makedirs(self.persist_directory, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_directory)
        
        # Initialize embedding function
        self.embedding_fn = LocalEmbeddingFunction()
        
        # Get or create collection
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_fn
        )

    def add_documents(self, documents: list[str], metadatas: list[dict], ids: list[str]):
        """Add chunks of text to the vector database."""
        if not documents:
            return
        self.collection.add(
            documents=documents,
            metadatas=metadatas,
            ids=ids
        )
    
    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """Search for top_k most similar chunks to the query."""
        if self.collection.count() == 0:
            return []

        results = self.collection.query(
            query_texts=[query],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        if not docs:
            return []

        best_distance = distances[0]
        margin = max(0.12, best_distance * 0.08)
        filtered = []
        seen = set()

        for doc, meta, distance in zip(docs, metas, distances):
            if distance > best_distance + margin:
                continue

            source = meta.get("source") or "Knowledge base"
            chunk_index = meta.get("chunk_index")
            key = (source, chunk_index)
            if key in seen:
                continue
            seen.add(key)

            filtered.append({
                "content": doc,
                "metadata": meta,
                "distance": distance,
            })

        if not filtered and docs:
            filtered.append({
                "content": docs[0],
                "metadata": metas[0],
                "distance": distances[0],
            })

        logger.debug(
            "RAG search query: '%s' returned %d results (best_distance=%.4f, threshold=%.4f)",
            query,
            len(filtered),
            best_distance,
            best_distance + margin,
        )
        return filtered
    
    def get_status(self) -> dict:
        """Return basic stats about the knowledge base."""
        return {
            "collection_name": self.collection_name,
            "document_count": self.collection.count()
        }
    
    def clear_database(self):
        """Delete all documents in the collection."""
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_fn
        )
