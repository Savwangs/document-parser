from typing import Literal
from pydantic import BaseModel, Field, model_validator

class Evidence(BaseModel):
    page: int = Field(ge=1)
    bbox: list[float] = Field(min_length=4, max_length=4)
    @model_validator(mode='after')
    def valid_box(self):
        x0,y0,x1,y1=self.bbox
        if not (0<=x0<x1<=1 and 0<=y0<y1<=1): raise ValueError('Invalid normalized box')
        return self

class Value(BaseModel):
    id: str
    field: str
    value: str | None
    data_type: Literal['money','decimal','date','text']
    currency: str | None = None
    raw_text: str | None = None
    page: int | None = None
    bbox: list[float] | None = None
    extraction_method: Literal['pdf_text','ocr'] | None = None
    status: Literal['extracted','missing','ambiguous'] = 'extracted'
    evidence: list[Evidence] = Field(default_factory=list)
    ocr_confidence: float | None = None
    @model_validator(mode='after')
    def valid_evidence(self):
        if self.status=='extracted':
            if self.value is None or self.page is None or self.bbox is None: raise ValueError('Extracted value requires evidence')
            Evidence(page=self.page,bbox=self.bbox)
        elif self.value is not None: raise ValueError('Unresolved value must be null')
        return self
class Row(BaseModel):
    id: str
    cells: list[Value]
class Table(BaseModel):
    id: str
    rows: list[Row]
class Page(BaseModel):
    page: int
    text: str
    blocks: list[dict]
    extraction_method: Literal['pdf_text','ocr']
class Result(BaseModel):
    schema_version: str = '1.0'
    document_id: str
    document_type: Literal['invoice','statement','contract','unknown'] = 'unknown'
    source_file: str
    source_sha256: str
    page_count: int = 0
    status: Literal['complete','partial','failed'] = 'partial'
    fields: list[Value] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    pages: list[Page] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
