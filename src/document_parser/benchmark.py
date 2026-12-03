import json,hashlib
from collections import defaultdict
from pathlib import Path
from .models import Result
from .generate import write_json

def iou(a,b):
    area=lambda r:max(0,r[2]-r[0])*max(0,r[3]-r[1])
    inter=area([max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])])
    return inter/(area(a)+area(b)-inter) if inter else 0

def benchmark():
    groups=defaultdict(lambda:defaultdict(float)); docs=[]
    for m in json.loads(Path('outputs/dataset/manifest.json').read_text()):
        ident=m['document_id']; truth=json.loads(Path(f'outputs/ground-truth/{ident}.json').read_text())
        result=Result.model_validate_json(Path(f'outputs/parser-results/{ident}.json').read_text())
        pred={f.id:f for f in result.fields}
        for table in result.tables:
            pred.update({c.id:c for row in table.rows for c in row.cells})
        gt={f['id']:f for f in truth['fields']}; extracted={k:f for k,f in pred.items() if f.status=='extracted'}
        stats={'documents':1,'classification_correct':int(result.document_type==m['document_type']),'expected':len(gt),'extracted':len(extracted),'located':0,'exact':0,'numeric_expected':0,'numeric_exact':0,'page_correct':0,'iou_sum':0,'rows_expected':len({f['row'] for f in gt.values() if f['row']}),'rows_extracted':sum(len(t.rows) for t in result.tables),'cells_expected':sum(bool(f['row']) for f in gt.values()),'cells_exact':0,'failed':int(result.status=='failed'),'review':sum(f.status!='extracted' for f in pred.values()),'false_extractions':len(set(extracted)-set(gt))}
        for k,g in gt.items():
            p=extracted.get(k); exact=bool(p and p.value==g['value']); stats['exact']+=exact
            numeric=g['data_type'] in ('money','decimal'); stats['numeric_expected']+=numeric; stats['numeric_exact']+=numeric and exact
            stats['cells_exact']+=bool(g['row']) and exact
            if p:
                stats['located']+=1; same=p.page==g['page']; stats['page_correct']+=same; stats['iou_sum']+=iou(p.bbox,g['bbox']) if same else 0
        docs.append({'document_id':ident,**stats})
        for key in ['all',m['quality'],m['split'],m['document_type'],m['split']+'/'+m['quality']]:
            for k,v in stats.items(): groups[key][k]+=v
    report={}
    for key,s in groups.items():
        report[key]={**s,'classification_accuracy':s['classification_correct']/s['documents'],'field_precision':s['located']/max(1,s['extracted']),'field_recall':s['located']/s['expected'],'value_accuracy':s['exact']/s['expected'],'numeric_accuracy':s['numeric_exact']/s['numeric_expected'],'cell_accuracy':s['cells_exact']/s['cells_expected'],'page_accuracy':s['page_correct']/max(1,s['located']),'mean_bbox_iou':s['iou_sum']/max(1,s['located'])}
    write_json(Path('outputs/reports/benchmark.json'),{'parser_sha256':hashlib.sha256(Path('src/document_parser/parser.py').read_bytes()).hexdigest(),'groups':report,'documents':docs})
    lines=['# Extraction benchmark','','All expected values are the denominator; missing and ambiguous values count as incorrect. Rows match by reading-order IDs. Field precision measures field identification, not correct values. Bounding-box IoU is conditional on extracted fields.','', '| Group | Documents | Numerical accuracy | Field recall | Cell accuracy | Mean box IoU |','|---|---:|---:|---:|---:|---:|']
    for key,s in report.items(): lines.append(f"| {key} | {int(s['documents'])} | {s['numeric_accuracy']:.1%} | {s['field_recall']:.1%} | {s['cell_accuracy']:.1%} | {s['mean_bbox_iou']:.3f} |")
    lines+=['','Targets: native ≥95%, clean scans ≥85%. Degraded scans are stress cases.','', 'Limitations: bounded English label vocabulary; EUR implies decimal comma; rotated raster pages are not automatically deskewed; arbitrary clauses remain full text. No production-generalization claim.']
    Path('outputs/reports/benchmark.md').write_text('\n'.join(lines)+'\n'); print('\n'.join(lines))
