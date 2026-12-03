"""PDF-only parser. No generator or benchmark imports permitted."""
import hashlib,re
from decimal import Decimal, InvalidOperation
from pathlib import Path
import fitz
import pytesseract
from PIL import Image
from .models import Result,Value,Page,Table,Row

LABELS = {
 'invoice_number':['Invoice number','Invoice no.'], 'invoice_date':['Invoice date','Date issued'],
 'supply_date':['Supply date'], 'due_date':['Due date'], 'supplier':['Supplier','Issued by'],
 'customer':['Bill to','Customer'], 'currency':['Currency'], 'subtotal':['Subtotal','Net amount'],
 'discount':['Invoice discount'], 'tax':['VAT','Consumption tax','Tax'], 'invoice_total':['Total due','Amount payable','Invoice total'],
 'account_number':['Account number'], 'account_holder':['Account holder'],
 'period_start':['Period start'], 'period_end':['Period end'],
 'opening_balance':['Opening balance','Starting balance'], 'closing_balance':['Closing balance','Ending balance'],
 'credits':['Total credits'], 'debits':['Total debits'],
 'contract_number':['Agreement number'], 'effective_date':['Effective date'],
 'provider':['Provider'], 'client':['Client'], 'contract_value':['Contract value','Total consideration']}
MONEY={'subtotal','discount','tax','invoice_total','opening_balance','closing_balance','credits','debits','contract_value','unit_price','line_discount','amount','balance'}
HEADERS={'Description':'description','Qty':'quantity','Unit price':'unit_price','Discount':'line_discount','Amount':'amount','Date':'date','Balance':'balance','Milestone':'description','Due date':'date'}
REQUIRED={'invoice':['invoice_number','invoice_date','supplier','customer','invoice_total'],'statement':['account_number','opening_balance','closing_balance'],'contract':['contract_number','provider','client','contract_value']}

def number(raw, european=False):
    s=raw.strip(); negative=s.startswith('(') and s.endswith(')')
    s=re.sub(r'\b(?:USD|EUR|GBP|JPY)\b','',s)
    s=re.sub(r'[$€£¥\s()]','',s)
    if european: s=s.replace('.','').replace(',','.')
    else: s=s.replace(',','')
    if not re.fullmatch(r'-?\d+(?:\.\d+)?',s): raise ValueError('Ambiguous number')
    value=Decimal(s)
    if negative: value=-value
    return format(value,'f')

def lines(words):
    groups=[]
    for w in sorted(words,key=lambda w:((w[1]+w[3])/2,w[0])):
        cy=(w[1]+w[3])/2
        group=next((g for g in reversed(groups[-4:]) if abs(g[0]-cy)<max(3,(w[3]-w[1])*.48)),None)
        if group is None: groups.append([cy,[w]])
        else: group[1].append(w)
    return [sorted(g[1],key=lambda w:w[0]) for g in sorted(groups)]

def page_words(page):
    words=[]
    if len(page.get_text().strip())>=30:
        for w in page.get_text('words'):
            r=fitz.Rect(w[:4])*page.rotation_matrix
            words.append((*r,w[4],None))
        return words,'pdf_text'
    pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
    im=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
    data=pytesseract.image_to_data(im,config='--psm 6',output_type=pytesseract.Output.DICT)
    for i,t in enumerate(data['text']):
        if t.strip():
            x,y,w,h=[data[k][i]/2 for k in ('left','top','width','height')]
            words.append((x,y,x+w,y+h,t,float(data['conf'][i])))
    return words,'ocr'

def parse(path):
    path=Path(path)
    raw=path.read_bytes()
    result=Result(document_id=path.stem,source_file=path.name,source_sha256=hashlib.sha256(raw).hexdigest())
    try:
        doc=fitz.open(stream=raw,filetype='pdf')
        if doc.needs_pass: raise ValueError('Encrypted PDF requires password')
        result.page_count=len(doc); extracted=[]
        for p in doc:
            words,method=page_words(p); ls=lines(words)
            result.pages.append(Page(page=p.number+1,text='\n'.join(' '.join(w[4] for w in l) for l in ls),blocks=[{'text':w[4],'bbox':[w[0]/p.rect.width,w[1]/p.rect.height,w[2]/p.rect.width,w[3]/p.rect.height]} for w in words],extraction_method=method))
            extracted.append((p.rect.width,p.rect.height,ls,method))
        text='\n'.join(p.text for p in result.pages)
        low=text.lower()
        result.document_type=next((kind for kind,term in [('contract','services agreement'),('statement','account statement'),('invoice','invoice')] if term in low),'unknown')
        currency_match=re.search(r'Currency\s*:\s*(USD|EUR|GBP|JPY)',text,re.I)
        currency=currency_match[1].upper() if currency_match else None
        european=currency=='EUR'
        rows=[]; seen=set()
        def value(field,ws,pi,ident):
            width,height,_,method=extracted[pi]
            raw=' '.join(w[4] for w in ws); dtype='money' if field in MONEY else 'decimal' if field=='quantity' else 'date' if 'date' in field or field in ('period_start','period_end') else 'text'
            box=[min(w[0] for w in ws)/width,min(w[1] for w in ws)/height,max(w[2] for w in ws)/width,max(w[3] for w in ws)/height]
            box=[max(0,min(1,v)) for v in box]
            v=raw; status='extracted'
            try:
                if dtype in ('money','decimal'): v=number(raw,european)
                elif dtype=='date':
                    from datetime import date
                    v=date.fromisoformat(raw).isoformat()
            except (ValueError,InvalidOperation): v=None; status='ambiguous'
            return Value(id=ident,field=field,value=v,data_type=dtype,currency=currency if dtype=='money' else None,raw_text=raw,page=pi+1,bbox=box,extraction_method=method,status=status,ocr_confidence=min((w[5] for w in ws if w[5] is not None),default=None))
        for pi,(_,_,ls,_) in enumerate(extracted):
            columns=None
            for line in ls:
                txt=' '.join(w[4] for w in line)
                matched=False
                for field,aliases in LABELS.items():
                    for alias in aliases:
                        prefix=alias+':'
                        if txt.lower().startswith(prefix.lower()) and field not in seen:
                            n=len(prefix.split()); ws=line[n:]
                            if ws: result.fields.append(value(field,ws,pi,field)); seen.add(field)
                            matched=True; columns=None; break
                    if matched: break
                if matched: continue
                # Locate column labels dynamically, never from template coordinates.
                if ('Description' in txt or 'Milestone' in txt) and ('Amount' in txt or 'Balance' in txt):
                    columns=[]; idx=0
                    while idx<len(line):
                        hit=False
                        for label,key in sorted(HEADERS.items(),key=lambda kv:-len(kv[0])):
                            n=len(label.split())
                            if ' '.join(w[4] for w in line[idx:idx+n])==label:
                                columns.append((line[idx][0],key)); idx+=n; hit=True; break
                        if not hit: idx+=1
                    continue
                if columns and len(columns)>=2:
                    buckets=[[] for _ in columns]
                    for w in line:
                        col=max((j for j,(x,_) in enumerate(columns) if w[0]>=x-5),default=0)
                        buckets[col].append(w)
                    numeric=[j for j,(_,key) in enumerate(columns) if key in MONEY]
                    if not numeric or not all(buckets[j] and re.search(r'\d', ' '.join(w[4] for w in buckets[j])) for j in numeric):
                        columns=None; continue
                    rid=f'row-{len(rows)+1:03}'
                    rows.append(Row(id=rid,cells=[value(key,buckets[j],pi,f'{rid}.{key}') for j,(_,key) in enumerate(columns) if buckets[j]]))
        if rows: result.tables=[Table(id='primary',rows=rows)]
        for f in REQUIRED.get(result.document_type,[]):
            if f not in seen: result.fields.append(Value(id=f,field=f,value=None,data_type='money' if f in MONEY else 'text',status='missing'))
        if not text.strip(): result.warnings.append('No readable text')
        if not rows: result.warnings.append('No supported table found')
        if result.document_type=='unknown': result.warnings.append('Unsupported document type')
        unresolved=[f.id for f in result.fields+[c for r in rows for c in r.cells] if f.status!='extracted']
        result.warnings += ['Unresolved field: '+f for f in unresolved]
        result.status='partial' if result.warnings else 'complete'
        doc.close()
    except Exception as exc:
        result.status='failed'; result.warnings.append(f'{type(exc).__name__}: {exc}')
    return result
