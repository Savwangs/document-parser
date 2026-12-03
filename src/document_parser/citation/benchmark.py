"""Benchmark-only integration with the private answer files."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .checker import verify
from .report import CheckReport
from .scenarios import SCENARIOS, mutate

ROOT = Path('outputs')
NATIVE_INVOICE='invoice-001'
NATIVE_STATEMENT='statement-002'
EXPECTED = {
    'changed_digit':{'value_mismatch'}, 'shifted_decimal':{'value_mismatch'}, 'dropped_sign':{'value_mismatch'},
    'wrong_currency':{'currency_mismatch'}, 'wrong_page':{'empty_location','invalid_location','context_mismatch','value_mismatch'},
    'shifted_box':{'empty_location'}, 'oversized_box':{'oversized_box','multiple_numbers'},
    'out_of_bounds':{'invalid_location'}, 'repeated_amount':{'context_mismatch'},
    'swapped_totals':{'context_mismatch'}, 'omitted_row':{'row_count_mismatch'},
    'duplicated_row':{'duplicate_citation','row_count_mismatch'},
    'duplicate_identifier':{'duplicate_identifier'}, 'wrong_hash':{'hash_mismatch'},
    'balanced_change':{'value_mismatch'},
}

def known_claims(ident):
    answers=json.loads((ROOT/'ground-truth'/f'{ident}.json').read_text())
    import pymupdf
    pdf=ROOT/'dataset'/f'{ident}.pdf'
    with pymupdf.open(pdf) as source:
        page_count=len(source)
    supplied=dict(document_id=ident,document_type=answers['document_type'],source_file=pdf.name,
                  source_sha256=sha256(pdf.read_bytes()).hexdigest(),page_count=page_count)
    rows={}
    fields=[]
    for original in answers['fields']:
        field=dict(original)
        row=field.pop('row')
        field.update(status='extracted',raw_text=None,extraction_method=None)
        if row:
            rows.setdefault(row,[]).append(field)
        else:
            fields.append(field)
    supplied.update(fields=fields,tables=[{'id':'primary','rows':[{'id':i,'cells':c} for i,c in rows.items()]}],
                    pages=[],warnings=[],status='complete')
    return supplied

def inconsistent_fixture(directory):
    """Create an independently readable contract with 100 + 200 != 400."""
    from reportlab.pdfgen.canvas import Canvas
    pdf=directory/'inconsistent.pdf'
    canvas=Canvas(str(pdf),pagesize=(612,792),invariant=1)
    def put(value, x, y):
        canvas.setFont('Helvetica',10)
        canvas.drawString(x,792-y,value)
    for text,x,y in [('SERVICES AGREEMENT',42,44),('Currency:',42,108),('USD',192,108),
                     ('Contract value:',42,180),('400.00',192,180),
                     ('Milestone',42,220),('Due date',340,220),('Amount',500,220),
                     ('Mobilization',42,245),('2027-01-01',340,245),('100.00',500,245),
                     ('Acceptance',42,270),('2027-03-01',340,270),('200.00',500,270),
                     ('3. Signatures',42,330)]:
        put(text,x,y)
    canvas.save()
    from reportlab.pdfbase.pdfmetrics import stringWidth
    def field(ident,key,value,x,y,typ):
        return dict(id=ident,field=key,value=value,data_type=typ,currency='USD' if typ=='money' else None,
                    page=1,bbox=[x/612,(y-7.18)/792,(x+stringWidth(value,'Helvetica',10))/612,(y+2.07)/792])
    rows=[]
    for idx,(description,date,amount,y) in enumerate([('Mobilization','2027-01-01','100.00',245),('Acceptance','2027-03-01','200.00',270)],1):
        row=f'row-{idx:03}'
        rows.append(dict(id=row,cells=[field(f'{row}.{key}',key,v,x,y,typ) for key,v,x,typ in
            [('description',description,42,'text'),('date',date,340,'date'),('amount',amount,500,'money')]]))
    claims=dict(document_id='printed-inconsistency',document_type='contract',source_file=pdf.name,
                source_sha256=sha256(pdf.read_bytes()).hexdigest(),page_count=1,
                fields=[field('contract_value','contract_value','400.00',192,180,'money')],
                tables=[dict(id='primary',rows=rows)])
    return pdf,claims

def benchmark(output):
    output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/'dataset'/'manifest.json').read_text())
    native=[m['document_id'] for m in manifest if m['quality']=='native']
    clean=[m['document_id'] for m in manifest if m['quality']=='clean_scan']
    degraded=[m['document_id'] for m in manifest if m['quality']=='degraded_scan']
    controlled=[(ident,'original') for ident in native+clean+degraded]
    controlled += [(NATIVE_STATEMENT if scenario=='dropped_sign' else NATIVE_INVOICE,scenario)
                   for scenario in SCENARIOS if scenario!='original']
    quality={m['document_id']:m['quality'] for m in manifest}
    with TemporaryDirectory(prefix='citation-benchmark-',dir='work' if Path('work').is_dir() else None) as tmp:
        temp=Path(tmp)
        def run(spec):
            track,ident,scenario=spec
            pdf=ROOT/'dataset'/f'{ident}.pdf'
            expected = EXPECTED.get(scenario,set())
            evidence_output=None
            if track=='actual':
                path=ROOT/'parser-results'/f'{ident}.json'
            else:
                if scenario=='source_inconsistency':
                    evidence_output=output/'printed-inconsistency'
                    evidence_output.mkdir(exist_ok=True)
                    pdf,claims=inconsistent_fixture(evidence_output)
                    expected={'source_inconsistency'}
                else:
                    claims=mutate(known_claims(ident),scenario)
                    if (ident,scenario)==(NATIVE_INVOICE,'balanced_change'):
                        evidence_output=output/'balanced-change'
                path=evidence_output/'claims.json' if evidence_output else temp/f'{ident}-{scenario}.json'
                path.write_text(json.dumps(claims))
            report=verify(pdf,path,evidence_output)
            findings=report.input_findings+report.citations+report.completeness+report.arithmetic
            definite_codes={f.code for f in findings if f.status=='fail'}
            located=sum(c.observed_bbox is not None for c in report.citations)
            localized_correct=0
            if scenario=='original':
                from ..benchmark import iou
                truth={f['id']:f for f in json.loads((ROOT/'ground-truth'/f'{ident}.json').read_text())['fields']}
                localized_correct=sum(c.observed_bbox is not None and c.subject in truth and
                                      c.page==truth[c.subject]['page'] and
                                      iou(c.observed_bbox,truth[c.subject]['bbox'])>=.5 for c in report.citations)
            return dict(track=track,document_id=ident,scenario=scenario,quality=quality.get(ident,'native'),
                        verdict=report.status,expected_codes=sorted(expected),matched=bool(expected&definite_codes),
                        codes=dict(Counter(f.code for f in findings)),citation_count=len(report.citations),
                        localized=located,localized_correct=localized_correct,seconds=report.elapsed_seconds)
        specs=[('controlled',i,s) for i,s in controlled]
        specs += [('controlled','printed-inconsistency','source_inconsistency')]
        specs += [('actual',m['document_id'],'original') for m in manifest]
        import os
        os.environ.setdefault('OMP_THREAD_LIMIT','1')
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(run,specs))
    groups=defaultdict(Counter)
    for case in results:
        key = (f"actual/{case['quality']}" if case['track']=='actual' else
               f"control/{case['quality']}" if case['scenario']=='original' else case['scenario'])
        counts=groups[key]
        counts[case['verdict']]+=1
        counts['expected finding']+=int(case['matched'])
        if case['expected_codes'] and case['verdict']=='pass':
            counts['incorrect pass']+=1
    frozen=sha256(b''.join((Path(__file__).parent/name).read_bytes() for name in
                          ('source.py','checker.py','arithmetic.py','report.py'))).hexdigest()
    payload=dict(checker_sha256=frozen,groups={k:dict(v) for k,v in groups.items()},cases=results)
    (output/'benchmark.json').write_text(json.dumps(payload,indent=2)+'\n')
    (output/'schema.json').write_text(json.dumps(CheckReport.model_json_schema(),indent=2)+'\n')
    lines=['# Citation checker benchmark','',
           'Controls use private answer boxes. The actual-parser track uses the 60 existing results. '
           'Both tracks supply only PDF and parser JSON to the checker. These are development fixtures.','',
           '| Group | Pass | Fail | Review | Error | Expected failure code | Incorrect pass |',
           '|---|---:|---:|---:|---:|---:|---:|']
    for key,counts in groups.items():
        lines.append('| '+key+' | '+' | '.join(str(counts[k]) for k in
                     ('pass','fail','needs_review','error','expected finding','incorrect pass'))+' |')
    total=sum(r['citation_count'] for r in results)
    native_valid=[r for r in results if r['track']=='controlled' and r['quality']=='native' and r['scenario']=='original']
    mutations=[r for r in results if r['expected_codes']]
    lines+=['',f"Definite expected findings: {sum(r['matched'] for r in mutations)}/{len(mutations)}.",
            f"Native control false failures: {sum(r['verdict']=='fail' for r in native_valid)}/{len(native_valid)}.",
            f"Observed rectangles reported: {sum(r['localized'] for r in results)}/{total} citations.",
            f"Original outputs and controls with correct page and box IoU ≥ 0.5: "
            f"{sum(r['localized_correct'] for r in results)}/{sum(r['citation_count'] for r in results if r['scenario']=='original')} citations.",
            f"Median checker wall time with four concurrent workers: {median(r['seconds'] for r in results):.2f} seconds.",
            'Review is abstention. Localization counts observed rectangles, including mismatched values.']
    (output/'benchmark.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines))
    return payload
