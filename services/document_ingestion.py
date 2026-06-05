import os
import uuid
import fitz  # PyMuPDF
from docx import Document

from langchain_text_splitters import RecursiveCharacterTextSplitter, CharacterTextSplitter
from providers.rag_provider import RAGProvider

class DocumentIngestionService:
    def __init__(self, rag_provider: RAGProvider):
        self.rag_provider = rag_provider

    def extract_text(self, file_path: str, filename: str) -> str:
        """Extract text from PDF, DOCX, or TXT."""
        ext = filename.lower().split('.')[-1]
        text = ""

        if ext == "pdf":
            try:
                doc = fitz.open(file_path)
                for page in doc:
                    text += page.get_text() + "\n"
            except Exception as e:
                raise ValueError(f"Failed to read PDF: {e}")

        elif ext == "docx":
            try:
                doc = Document(file_path)
                text = "\n".join([para.text for para in doc.paragraphs])
            except Exception as e:
                raise ValueError(f"Failed to read DOCX: {e}")

        elif ext == "txt":
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    text = f.read()
            except Exception as e:
                raise ValueError(f"Failed to read TXT: {e}")
        else:
            raise ValueError(f"Unsupported file format: {ext}")

        return text

    def chunk_text(self, text: str, strategy: str = "recursive", chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
        """Chunk text using specified strategy."""
        if strategy == "recursive":
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                separators=["\n\n", "\n", " ", ""]
            )
        elif strategy == "fixed":
            splitter = CharacterTextSplitter(
                separator="",  # Split anywhere
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )
        elif strategy == "paragraph":
            splitter = CharacterTextSplitter(
                separator="\n\n",
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )
        else:
            raise ValueError(f"Unknown chunking strategy: {strategy}")

        return splitter.split_text(text)

    def process_and_ingest(self, file_path: str, filename: str, strategy: str = "recursive", chunk_size: int = 1000, chunk_overlap: int = 200):
        """Extract text, chunk it, and add to Vector DB."""
        # 1. Extract text
        text = self.extract_text(file_path, filename)
        if not text.strip():
            raise ValueError("No text could be extracted from the document.")

        # 2. Chunk text
        chunks = self.chunk_text(text, strategy, chunk_size, chunk_overlap)

        # 3. Ingest into Vector DB
        metadatas = [{"source": filename, "strategy": strategy, "chunk_index": i} for i in range(len(chunks))]
        ids = [f"{filename}_{uuid.uuid4().hex[:8]}" for _ in chunks]
        
        self.rag_provider.add_documents(documents=chunks, metadatas=metadatas, ids=ids)
        
        return len(chunks)
