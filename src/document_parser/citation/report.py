"""Machine-readable findings and standalone HTML rendering."""
from html import escape
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal['pass', 'fail', 'needs_review']

class Finding(BaseModel):
    subject: str
    status: Status
    code: str
    detail: str

class Citation(Finding):
    field: str
    table: str | None = None
    row: str | None = None
    claimed: str | None = None
    observed: str | None = None
    page: int | None = None
    bbox: list[float] | None = None
    observed_bbox: list[float] | None = None
    crop: str | None = None
    evidence_status: Status = 'needs_review'
    context_status: Status = 'needs_review'

class Equation(Finding):
    expression: str
    operands: dict[str, str] = Field(default_factory=dict)
    expected: str | None = None
    reported: str | None = None
    difference: str | None = None

class CheckReport(BaseModel):
    schema_version: Literal['1.0'] = '1.0'
    checker_version: Literal['1.0'] = '1.0'
    configuration: dict = Field(default_factory=lambda: {
        'tolerance_points': 2, 'minimum_coverage': .9, 'maximum_area_ratio': 4,
        'rounding': 'ROUND_HALF_UP', 'ocr': 'Tesseract English',
    })
    input_status: Literal['valid', 'invalid', 'error'] = 'valid'
    status: Literal['pass', 'fail', 'needs_review', 'error'] = 'needs_review'
    document_id: str | None = None
    document_type: str | None = None
    source_sha256: str | None = None
    input_findings: list[Finding] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    completeness: list[Finding] = Field(default_factory=list)
    arithmetic: list[Equation] = Field(default_factory=list)
    pages: dict[int, str] = Field(default_factory=dict)
    elapsed_seconds: float = 0

def write_report(report: CheckReport, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'report.json').write_text(report.model_dump_json(indent=2) + '\n')
    content = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Citation report</title>',
               '<style>body{font:16px system-ui;max-width:960px;margin:40px auto;padding:0 20px}'
               'li{margin:12px 0}code{overflow-wrap:anywhere}</style>',
               f'<h1>{escape(report.document_id or "Citation report")}</h1><p>{report.status.upper()}</p>']
    for title, findings in [('Input', report.input_findings), ('Citations', report.citations),
                            ('Completeness', report.completeness), ('Arithmetic', report.arithmetic)]:
        content.append(f'<h2>{title}</h2><ul>')
        for finding in findings:
            details = f'{finding.status} | {finding.subject} | {finding.detail}'
            if isinstance(finding, Citation):
                details += f' | Claimed {finding.claimed}, observed {finding.observed}'
            elif isinstance(finding, Equation):
                details += f' | {finding.expression}; expected {finding.expected}, reported {finding.reported}'
            content.append(f'<li>{escape(details)}</li>')
        content.append('</ul>')
    (output / 'report.html').write_text('\n'.join(content) + '\n')
