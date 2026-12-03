import hashlib
import json
import os
from pathlib import Path
import shutil

import pdfplumber
import pymupdf as fitz
import pytest
from reportlab.pdfgen.canvas import Canvas

from document_parser.citation.arithmetic import equations
from document_parser.citation.benchmark import EXPECTED, inconsistent_fixture, known_claims
from document_parser.citation.checker import verify
from document_parser.citation.report import CheckReport
from document_parser.citation.scenarios import mutate
from document_parser.citation.source import SourcePage, decimal_value
from document_parser.models import Value

os.environ.setdefault('OMP_THREAD_LIMIT','1')
ROOT=Path('outputs').resolve()

def run(tmp_path, pdf, data, output=None):
    claims=tmp_path/'test.json'
    claims.write_text(json.dumps(data))
    return verify(pdf,claims,output)

def codes(report):
    return {f.code for f in report.input_findings+report.completeness+report.citations+report.arithmetic if f.status=='fail'}

@pytest.mark.parametrize('scenario', EXPECTED)
def test_controlled_scenarios(tmp_path, scenario):
    ident='statement-002' if scenario=='dropped_sign' else 'invoice-001'
    pdf=ROOT/'dataset'/f'{ident}.pdf'
    original=known_claims(ident)
    original_bytes=json.dumps(original)
    report=run(tmp_path,pdf,mutate(original,scenario))
    assert json.dumps(original)==original_bytes
    assert report.status=='fail'
    assert codes(report)&EXPECTED[scenario]
    if scenario=='balanced_change':
        assert report.arithmetic
        assert all(eq.status=='pass' for eq in report.arithmetic)
    if scenario=='out_of_bounds':
        assert any(c.status=='pass' for c in report.citations)

def test_source_inconsistency(tmp_path):
    pdf,data=inconsistent_fixture(tmp_path)
    report=run(tmp_path,pdf,data)
    assert all(c.status=='pass' for c in report.citations)
    assert any(e.code=='source_inconsistency' and e.difference=='100.00' for e in report.arithmetic)

def test_independent_inputs(tmp_path, monkeypatch):
    pdf=tmp_path/'renamed.pdf'
    shutil.copyfile(ROOT/'dataset'/'invoice-001.pdf',pdf)
    data=known_claims('invoice-001')
    data['pages']=[dict(page=1,text='Invoice total: 999.00',blocks=[],extraction_method='pdf_text')]
    for f in data['fields']:
        f['raw_text']='Invented evidence'
    output=tmp_path/'report'
    monkeypatch.chdir(tmp_path)
    report=run(tmp_path,pdf,data,output)
    assert report.status=='pass'
    assert CheckReport.model_validate_json((output/'report.json').read_text())==report
    assert all((output/c.crop).is_file() for c in report.citations)

def test_invalid_json_and_unreadable_pdf(tmp_path):
    pdf=tmp_path/'file.pdf'; pdf.write_bytes(b'broken')
    claims=tmp_path/'invalid.json'; claims.write_text('{')
    assert verify(pdf,claims).input_findings[0].code=='invalid_json'
    data=known_claims('invoice-001')
    data['source_sha256']=hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert run(tmp_path,pdf,data).status=='error'
    doc=fitz.open()
    doc.new_page()
    encrypted=tmp_path/'encrypted.pdf'
    doc.save(encrypted,encryption=fitz.PDF_ENCRYPT_AES_256,owner_pw='owner',user_pw='test')
    data['source_sha256']=hashlib.sha256(encrypted.read_bytes()).hexdigest()
    assert run(tmp_path,encrypted,data).input_findings[0].code=='encrypted_pdf'

@pytest.mark.parametrize("rotation", [0,90,180,270])
def test_rendered_rotation_and_crop_geometry(tmp_path,rotation):
    path=tmp_path/'base.pdf'
    canvas=Canvas(str(path),pagesize=(400,500))
    canvas.drawString(100,350,'123.45')
    canvas.save()
    rotated=tmp_path/'rotated.pdf'
    with fitz.open(path) as pdf:
        pdf[0].set_cropbox(fitz.Rect(40,50,330,450))
        pdf[0].set_rotation(rotation)
        pdf.save(rotated)
    with fitz.open(rotated) as pdf, pdfplumber.open(rotated) as other:
        page=SourcePage(pdf[0],other.pages[0])
        expected=fitz.Rect(pdf[0].get_text('words')[0][:4])*pdf[0].rotation_matrix
        assert page.native
        assert page.rect.contains(page.native[0].box)
        assert (page.native[0].box & expected).get_area()/page.native[0].box.get_area()>.75

@pytest.mark.parametrize(('raw','mark','expected'),[
    ('(1.234,56)',',','-1234.56'),('1,234.56','.', '1234.56'),
    ('¥12,500','.', '12500'),('− 72,50',',','-72.50')])
def test_number_patterns(raw,mark,expected):
    assert str(decimal_value(raw,mark))==expected

def test_ambiguous_grouping():
    with pytest.raises(ValueError):
        decimal_value('1,234')

def test_rounding_and_currency():
    def value(key,text,kind='money',currency='USD'):
        return Value(id=key,field=key,value=text,data_type=kind,currency=currency,page=1,bbox=[.2,.3,.4,.5])
    row={'quantity':value('quantity','1.005','decimal',None),'unit_price':value('unit_price','1'),
         'line_discount':value('line_discount','0'),'amount':value('amount','1.01')}
    line=equations('invoice',{},[row],[],False,'USD')[0]
    assert (line.status,line.expected)==('pass','1.01')
    row['amount']=value('amount','1.0101')
    assert equations('invoice',{},[row],[],False,'USD')[0].status=='fail'
    row['amount']=value('amount','1.01',currency='GBP')
    assert equations('invoice',{},[row],[],False,'USD')[0].status=='needs_review'

def test_scanned_evidence(tmp_path):
    native=ROOT/'dataset'/'statement-004.pdf'
    report=run(tmp_path,native,known_claims('statement-004'))
    assert any(c.status=='pass' for c in report.citations)
    degraded=ROOT/'dataset'/'statement-010.pdf'
    report=run(tmp_path,degraded,known_claims('statement-010'))
    assert report.status=='needs_review'
