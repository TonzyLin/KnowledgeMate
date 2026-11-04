
from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    document_id: str
    file_name: str
    file_hash: str | None = None
    version: int | None = None
    chunk_count: int | None = None


class DocumentListResponse(BaseModel):
    documents: list[dict]


class DocumentUploadResponse(BaseModel):
    document_id: str
    file_name: str
    chunk_count: int
    status: str


class DocumentRollbackRequest(BaseModel):
    target_version: int = Field(gt=0)


class DocumentOperationResponse(BaseModel):
    message: str
    document_id: str
    affected_chunks: int | None = None


class ChunkItem(BaseModel):
    chunk_id: str | None = None
    chunk_index: int | None = None
    content: str | None = None
    document_id: str | None = None
    version: int | str | None = None
    file_name: str | None = None
    page_number: int | None = None
    paragraph_index: int | None = None
    char_start: int | None = None
    char_end: int | None = None


class DocumentChunksResponse(BaseModel):
    document_id: str
    version: int | None = None
    total: int
    chunks: list[ChunkItem]
