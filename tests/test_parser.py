import json, shutil
from pathlib import Path
from decimal import Decimal as D
import fitz,pytest
from document_parser.parser import number,parse
from document_parser.models import Result,Evidence

@pytest.mark.parametrize('raw,eu,expected',[('1,234.56',False,'1234.56'),('1.234,56',True,'1234.56'),('(125.00)',False,'-125.00'),('-25',False,'-25'),('JPY 1,000',False,'1000')])
def test_numbers(raw,eu,expected): assert number(raw,eu)==expected

def test_invalid_number():
    with pytest.raises(ValueError): number('12O.00')
def test_invalid_bbox():
    with pytest.raises(ValueError): Evidence(page=0,bbox=[0,0,1,1])
    with pytest.raises(ValueError): Evidence(page=1,bbox=[.5,0,.4,1])
def test_pdf_only_isolation(tmp_path,monkeypatch):
    target=tmp_path/'unrelated-name.pdf'; shutil.copy('outputs/dataset/invoice-001.pdf',target)
    monkeypatch.chdir(tmp_path)
    result=parse(target)
    assert result.document_type=='invoice'
    assert any(f.field=='invoice_total' and f.value is not None for f in result.fields)
    assert len(result.tables[0].rows)==28

def test_corrupt_and_encrypted(tmp_path):
    p=tmp_path/'bad.pdf'; p.write_bytes(b'not a pdf'); assert parse(p).status=='failed'
    d=fitz.open(); d.new_page(); d.save(tmp_path/'secret.pdf',encryption=fitz.PDF_ENCRYPT_AES_256,owner_pw='owner',user_pw='secret')
    assert parse(tmp_path/'secret.pdf').status=='failed'
def test_rotation(tmp_path):
    d=fitz.open('outputs/dataset/invoice-002.pdf'); d[0].set_rotation(90); p=tmp_path/'rotated.pdf'; d.save(p)
    result=parse(p)
    for page in result.pages:
        for block in page.blocks: assert all(0<=v<=1 for v in block['bbox'])
def test_all_outputs_and_arithmetic():
    manifest=json.loads(Path('outputs/dataset/manifest.json').read_text()); assert len(manifest)==60
    assert sum(m['split']=='held_out' for m in manifest)==16
    for m in manifest:
        ident=m['document_id']; Result.model_validate_json(Path(f'outputs/parser-results/{ident}.json').read_text())
        truth=json.loads(Path(f'outputs/ground-truth/{ident}.json').read_text())['fields']; f={x['field']:x['value'] for x in truth if not x['row']}; rows={}
        for x in truth:
            if x['row']: rows.setdefault(x['row'],{})[x['field']]=x['value']
        if m['document_type']=='invoice':
            for r in rows.values(): assert D(r['quantity'])*D(r['unit_price'])-D(r['line_discount'])==D(r['amount'])
            assert sum(D(r['amount']) for r in rows.values())==D(f['subtotal'])
            assert D(f['subtotal'])-D(f['discount'])+D(f['tax'])==D(f['invoice_total'])
        elif m['document_type']=='statement':
            b=D(f['opening_balance'])
            for r in rows.values(): b+=D(r['amount']); assert b==D(r['balance'])
            assert b==D(f['closing_balance'])
        else: assert sum(D(r['amount']) for r in rows.values())==D(f['contract_value'])

def test_missing_and_ambiguous_fields(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    p=tmp_path/'ambiguous.pdf'; c=Canvas(str(p)); c.drawString(40,760,'INVOICE'); c.drawString(40,720,'Currency: USD'); c.drawString(40,680,'Total due: 12O.00'); c.save()
    result=parse(p); fields={f.field:f for f in result.fields}
    assert result.status=='partial'
    assert fields['invoice_total'].status=='ambiguous'
    assert fields['invoice_total'].value is None
    assert fields['supplier'].status=='missing'

def test_clean_scan_and_repeated_amounts():
    result=Result.model_validate_json(Path('outputs/parser-results/invoice-004.json').read_text())
    assert all(p.extraction_method=='ocr' for p in result.pages)
    assert len(result.tables[0].rows)==28
    assert len({r.id for r in result.tables[0].rows})==28
    assert all(c.page and c.bbox for r in result.tables[0].rows for c in r.cells)

def test_dataset_quality_and_raster_truth():
    from collections import Counter
    manifest=json.loads(Path('outputs/dataset/manifest.json').read_text())
    assert Counter(m['quality'] for m in manifest)=={'native':36,'clean_scan':12,'degraded_scan':12}
    for m in manifest:
        d=fitz.open('outputs/dataset/'+m['file'])
        if m['quality']!='native': assert all(not p.get_text().strip() for p in d)
        truth=json.loads(Path('outputs/ground-truth/'+m['document_id']+'.json').read_text())
        for f in truth['fields']: Evidence(page=f['page'],bbox=f['bbox'])
