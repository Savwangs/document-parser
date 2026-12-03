"""Verify a PDF and submitted JSON without consulting parser output text or fixtures."""
from collections import Counter, defaultdict
import hashlib
import io
import json
import math
from pathlib import Path
from time import perf_counter

import pdfplumber
import pymupdf as fitz
from pydantic import ValidationError
from pytesseract import TesseractError
from pdfminer.pdfexceptions import PDFException

from ..models import Result
from .arithmetic import equations, submitted_number
from .report import CheckReport, Citation, Finding, write_report
from .source import (LABELS, NUMERIC, TABLE_FIELDS, SourcePage, canonical, center_y,
                     document_format, group_lines, merged, numeric_body, numeric_tokens, page_rows)

def valid_box(box):
    return (isinstance(box, list) and len(box)==4 and
            all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in box) and
            box[0]<box[2] and box[1]<box[3])

def bad_location(value):
    return (value.get('status','extracted') == 'extracted' and
            (type(value.get('page')) is not int or value['page']<1 or not valid_box(value.get('bbox'))))

def load_claims(raw):
    data = json.loads(raw)
    invalid = {}
    if isinstance(data,dict):
        # Preserve schema validation while isolating coordinate errors per citation.
        values = list(data['fields']) if isinstance(data.get('fields'),list) else []
        for table in data.get('tables',[]) if isinstance(data.get('tables'),list) else []:
            if isinstance(table,dict) and isinstance(table.get('rows'),list):
                for row in table['rows']:
                    if isinstance(row,dict) and isinstance(row.get('cells'),list):
                        values.extend(row['cells'])
        for value in values:
            if isinstance(value,dict) and bad_location(value):
                key = str(value.get('id',''))
                # Keep the submitted operand for arithmetic and sanitize location
                # only for model loading. Never use the replacement as evidence.
                invalid[key] = (value.get('page'), value.get('bbox'))
                value.update(page=1,bbox=[0,0,1,1])
    return Result.model_validate(data), invalid

def point_box(box, page):
    return fitz.Rect(box[0]*page.rect.width,box[1]*page.rect.height,
                     box[2]*page.rect.width,box[3]*page.rect.height)

def normal_box(box, page):
    return [round(max(0,min(1,p/d)),6) for p,d in zip(box,[page.rect.width,page.rect.height]*2)]

def coverage(inner, outer):
    return (inner & outer).get_area() / inner.get_area() if inner.get_area() else 0

def candidates(tokens, claim, mark):
    tolerance = fitz.Rect(claim.x0-2,claim.y0-2,claim.x1+2,claim.y1+2)
    # Parse full row tokens before filtering by box, preserving signs and separators.
    return [(tok,value) for line in group_lines(tokens) for tok,value in numeric_tokens(line,mark)
            if coverage(tok.box,tolerance)>=.9]

def label_context(page, token, field):
    for line in page.lines:
        if abs(center_y(line[0].box)-center_y(token.box))>5:
            continue
        label = [t for t in line if t.box.x1<=token.box.x0+2]
        text = canonical(merged(label).text).rstrip(':').strip() if label else ''
        if text in LABELS.get(field,()):
            return 'pass'
        if any(text in aliases for aliases in LABELS.values()):
            return 'fail'
    return 'needs_review'

def row_context(source_rows, index, number, row, field, token, page_number):
    if index>=len(source_rows):
        return 'needs_review'
    source_page, source = source_rows[index]
    expected = source.get(field)
    if expected is None:
        return 'fail'
    if source_page!=page_number or coverage(token.box,expected.box+(-4,-4,4,4))<.75:
        if any(p==page_number and abs(center_y(token.box)-center_y(c.box))<5
               for p, cells in source_rows for c in cells.values()):
            return 'fail'
        return 'needs_review'
    for key in ('description','date'):
        if key not in source:
            continue
        sibling = row.get(key)
        if not sibling or not sibling.value:
            return 'needs_review'
        if canonical(sibling.value)!=canonical(source[key].text):
            return 'fail' if number.native else 'needs_review'
    return 'pass'

def check_citation(value, table, row_id, page, box, mark, currency, crop_reads, context, crop_name):
    finding = Citation(subject=value.id, field=value.field, table=table, row=row_id,
                       claimed=value.value, page=value.page, bbox=value.bbox, crop=crop_name,
                       status='needs_review', code='unreadable_evidence',detail='No unambiguous number read in the citation.')
    primary = page.native or page.visual
    inside = candidates(primary, box, mark)

    def finish(status, code, detail, evidence=None):
        finding.status,finding.code,finding.detail = status,code,detail
        finding.evidence_status = evidence or status
        return finding

    if len(inside)>1:
        return finish('fail','multiple_numbers','The citation encloses multiple printed numbers.')
    if not inside:
        if page.native and candidates(page.visual,box,mark):
            return finish('needs_review','ocr_disagreement','Rendered OCR found a number unsupported by the text layer.')
        touching = [token for token in primary if (token.box & box).get_area() > 0]
        if page.native and not touching:
            return finish('fail','empty_location','No visible text intersects the claimed location.')
        return finding
    token, observed = inside[0]
    finding.observed = str(observed)
    finding.observed_bbox = normal_box(token.box,page)
    if box.get_area() > 4*token.box.get_area():
        return finish('fail','oversized_box','The rectangle is over four times the printed number’s area.')
    # OCR verifies the rendered pixels independently of the text layer. On scans
    # both crop modes must also agree with the independently reconstructed page.
    visual = [page.visual] if page.native else crop_reads
    for reading in visual:
        corroborated = candidates(reading,box,mark)
        if len(corroborated)!=1 or corroborated[0][1]!=observed or corroborated[0][0].confidence<35:
            return finish('needs_review','ocr_disagreement','Rendered OCR could not corroborate the printed number and location.')
    finding.context_status = context(token)
    try:
        claimed = submitted_number(value.value)
    except ValueError:
        return finish('fail','invalid_number','The submitted value is not a supported decimal string.')
    if claimed!=observed:
        return finish('fail','value_mismatch','The printed number differs from the submitted value.')
    if value.field!='quantity':
        _, inline = numeric_body(token.text)
        source_codes = inline or ({currency} if currency else set())
        if len(source_codes)!=1 or value.currency is None:
            return finish('needs_review','currency_unresolved','Document currency could not be confirmed uniquely.')
        if value.currency not in source_codes or (inline and currency and currency not in inline):
            return finish('fail','currency_mismatch','Document currency disagrees with the submitted currency.')
    if finding.context_status=='fail':
        return finish('fail','context_mismatch','The number belongs to a different field, row, or column.', 'pass')
    if finding.context_status=='needs_review':
        return finish('needs_review','context_unresolved','A row or label could not be established independently.', 'pass')
    return finish('pass','verified','Printed number and surrounding context support the citation.')

def verify(pdf: Path, claims: Path, output: Path | None = None, progress=lambda stage:None):
    report = CheckReport()
    start = perf_counter()
    try:
        progress('Validating inputs')
        raw = pdf.read_bytes()
        report.source_sha256 = hashlib.sha256(raw).hexdigest()
        result, invalid = load_claims(claims.read_bytes())
        report.document_id,report.document_type = result.document_id,result.document_type
        if result.schema_version != '1.0':
            return _stop(report,'unsupported_schema','Expected parser schema version 1.0.')
        if result.source_sha256!=report.source_sha256:
            return _stop(report,'hash_mismatch','The PDF bytes do not match the submitted source hash.')
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if doc.needs_pass:
                return _stop(report,'encrypted_pdf','The PDF requires a password.',error=True)
            if not len(doc) or len(doc)!=result.page_count:
                return _stop(report,'page_count_mismatch','Submitted page count differs from the source PDF.')
            if any(p.rect.width*p.rect.height>2_000_000 for p in doc) or len(doc)>100:
                return _stop(report,'pdf_limits','The PDF exceeds the supported page size or count.',error=True)
            with pdfplumber.open(io.BytesIO(raw)) as plumber:
                pages = [SourcePage(p,q) for p,q in zip(doc,plumber.pages,strict=True)]
                _inspect(report,result,invalid,pages,output,progress)
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError) as exc:
        _stop(report,'invalid_json',f'Parser JSON is malformed or violates its schema ({type(exc).__name__}).')
    except (OSError, ValueError, RuntimeError, TesseractError, PDFException, fitz.FileDataError) as exc:
        _stop(report,'processing_error',str(exc),error=True)
    finally:
        report.elapsed_seconds=round(perf_counter()-start,3)
        if output is not None:
            write_report(report,output)
    return report

def _stop(report, code, detail, error=False):
    report.status = 'error' if error else 'fail'
    report.input_status = 'error' if error else 'invalid'
    report.input_findings.append(Finding(subject='input',status='fail',code=code,detail=detail))
    return report

def _inspect(report, result, invalid, pages, output, progress):
    if output is not None:
        output.mkdir(parents=True,exist_ok=True)
    progress('Reading document evidence')
    source_kind,currency,mark = document_format(pages)
    kind = source_kind or result.document_type
    if source_kind!=result.document_type or source_kind is None:
        mismatch = source_kind is not None and result.document_type!='unknown'
        report.completeness.append(Finding(subject='document type', status='fail' if mismatch else 'needs_review',
            code='document_type_mismatch' if mismatch else 'document_type_unresolved',
            detail=f'Submitted type {result.document_type}; source type {source_kind or "unresolved"}.'))
    source_rows = []
    uncertain = False
    for number,page in enumerate(pages,1):
        rows,problem = page_rows(page,kind)
        source_rows.extend((number,row) for row in rows)
        uncertain |= problem
    all_rows = [(table.id,row) for table in result.tables for row in table.rows]
    fields = {f.field:f for f in result.fields}
    scalar_fields = {
        'invoice': ('subtotal','discount','tax','invoice_total'),
        'statement': ('opening_balance','closing_balance','credits','debits'),
        'contract': ('contract_value',),
    }
    for key in scalar_fields.get(kind,()):
        if key not in fields:
            report.citations.append(Citation(subject=key,field=key,status='needs_review',
                code='missing_claim',detail='No claim was submitted for this supported numerical field.'))
    identifiers = {
        'field IDs': [f.id for f in result.fields]+[c.id for _,r in all_rows for c in r.cells],
        'scalar roles': [f.field for f in result.fields],
        'table IDs': [t.id for t in result.tables],
        'row IDs': [r.id for _,r in all_rows],
    }
    locations = [p.page for p in result.pages]
    if len(set(locations))!=len(locations) or any(not 1<=p<=len(pages) for p in locations):
        report.input_findings.append(Finding(subject='page metadata',status='fail',
            code='invalid_page_metadata',detail='Submission contains invalid or repeated page metadata references.'))
    for namespace, ids in identifiers.items():
        for ident,count in Counter(ids).items():
            if count>1:
                report.input_findings.append(Finding(subject=ident,status='fail',code='duplicate_identifier',detail=f'Duplicate in {namespace}.'))
    entries = [(v,None,None,None,{}) for v in result.fields]
    entries += [(v,t,r.id,i,{c.field:c for c in r.cells}) for i,(t,r) in enumerate(all_rows) for v in r.cells]
    on_page = defaultdict(list)
    for index,(value,table,row_id,_,_) in enumerate(entries):
        invalid_page = value.page is not None and not (1<=value.page<=len(pages))
        if value.field not in NUMERIC and value.data_type not in ('money','decimal') and value.id not in invalid and not invalid_page:
            continue
        invalid_secondary = any(e.page>len(pages) for e in value.evidence)
        if value.id in invalid or invalid_page or invalid_secondary:
            raw_page, raw_box = invalid.get(value.id,(value.page,value.bbox))
            report.citations.append(Citation(subject=value.id,field=value.field,table=table,row=row_id,
                claimed=value.value,status='fail',evidence_status='fail',code='invalid_location',
                page=raw_page if type(raw_page) is int else None,bbox=raw_box if valid_box(raw_box) else None,
                detail='The citation page or rectangle is invalid.'))
        elif value.status!='extracted' or len(value.evidence)>1 or any(
                e.page!=value.page or e.bbox!=value.bbox for e in value.evidence):
            report.citations.append(Citation(subject=value.id,field=value.field,table=table,row=row_id,
                claimed=value.value,status='needs_review',code='unresolved_claim',
                detail='Missing, ambiguous, or split evidence requires review.',page=value.page,bbox=value.bbox if valid_box(value.bbox) else None))
        else:
            on_page[value.page].append(index)
    used = Counter()
    for number,page in enumerate(pages,1):
        progress(f'Checking citations on page {number} of {len(pages)}')
        if output is not None:
            path = f'page-{number}.png'
            image = page.image.copy()
            image.thumbnail((1400,1800))
            image.save(output/path)
            report.pages[number] = path
        batch = on_page[number]
        boxes = [point_box(entries[i][0].bbox,page) for i in batch]
        reads = page.scan_crops(boxes) if not page.native else [None]*len(batch)
        for index,box,read in zip(batch,boxes,reads):
            v,table,rid,row_index,row = entries[index]
            crop_name = None
            if output is not None:
                crop_name = f'crop-{index+1}.png'
                crop,_ = page.crop(box,6)
                crop.save(output/crop_name)
            def context(token):
                if table is None:
                    return label_context(page,token,v.field)
                return row_context(source_rows,row_index,page,row,v.field,token,number)
            finding = check_citation(v,table,rid,page,box,mark,currency,read,context,crop_name)
            report.citations.append(finding)
            if table is not None:
                used[(number,tuple(v.bbox))]+=1
    if any(count>1 for count in used.values()):
        report.completeness.append(Finding(subject='table',status='fail',code='duplicate_citation',detail='Multiple table cells claim exactly the same printed region.'))
    keys = TABLE_FIELDS.get(kind,set())
    submitted = [{c.field:c for c in row.cells} for _,row in all_rows]
    structurally_valid = all(set(row)==keys and len(row)==len(original.cells)
                             for row,(_,original) in zip(submitted,all_rows))
    if not source_rows or uncertain or not source_kind:
        status,code='needs_review','table_unresolved'
    elif len(submitted)!=len(source_rows):
        status,code='fail','row_count_mismatch'
    elif not structurally_valid:
        status,code='fail','incomplete_row'
    else:
        status,code='pass','row_count_match'
    report.completeness.append(Finding(subject='table',status=status,code=code,
        detail=f'Located {len(source_rows)} supported source rows and {len(submitted)} submitted rows.'))
    context_mismatches = [c for c in report.citations if c.row and c.context_status=='fail']
    if context_mismatches:
        report.completeness.append(Finding(subject='row identity',status='fail',code='row_order_or_context_mismatch',
                                           detail='One or more cells cite a different source row or column.'))
    report.arithmetic = equations(kind,fields,submitted,report.citations,
        all(f.status=='pass' for f in report.completeness) and not report.input_findings,currency)
    statuses = {f.status for f in report.input_findings+report.citations+report.completeness+report.arithmetic}
    report.status = 'fail' if 'fail' in statuses else 'needs_review' if 'needs_review' in statuses else 'pass'
