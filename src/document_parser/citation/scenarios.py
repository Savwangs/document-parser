"""Deterministic demo mutations. These use submitted JSON only."""
from copy import deepcopy
from decimal import Decimal

SCENARIOS = {
    'original':'Original parser output',
    'changed_digit':'Change a digit',
    'shifted_decimal':'Shift a decimal',
    'dropped_sign':'Drop a negative sign',
    'wrong_currency':'Change currency',
    'wrong_page':'Cite the wrong page',
    'shifted_box':'Shift the citation box',
    'oversized_box':'Cite an oversized box',
    'out_of_bounds':'Cite outside the page',
    'repeated_amount':'Cite the same amount from another row',
    'swapped_totals':'Swap subtotal and invoice total',
    'omitted_row':'Omit a table row',
    'duplicated_row':'Duplicate a table row',
    'duplicate_identifier':'Duplicate a field ID',
    'wrong_hash':'Submit the wrong PDF hash',
    'balanced_change':'Change amounts while preserving arithmetic',
}

def mutate(baseline, name):
    data = deepcopy(baseline)
    if name=='original':
        return data
    fields = {f['field']:f for f in data.get('fields',[]) if f.get('value') is not None}
    rows = [r for t in data.get('tables',[]) for r in t['rows']]
    money = [f for f in fields.values() if f['data_type']=='money']
    preferred = next((fields[k] for k in ('invoice_total','closing_balance','contract_value') if k in fields),None)
    target = preferred or (money[0] if money else None)
    if name=='wrong_hash':
        data['source_sha256']='0'*64
    elif name in ('omitted_row','duplicated_row') and rows:
        table = next(t for t in data['tables'] if t['rows'])
        if name=='omitted_row':
            table['rows'].pop()
        else:
            row=deepcopy(table['rows'][-1])
            row['id']+='-copy'
            for cell in row['cells']:
                cell['id']+='-copy'
            table['rows'].append(row)
    elif name=='duplicate_identifier' and len(money)>=2:
        money[-1]['id']=money[0]['id']
    elif name=='swapped_totals' and 'subtotal' in fields and 'invoice_total' in fields:
        a,b=fields['subtotal'],fields['invoice_total']
        for key in ('value','page','bbox','raw_text'):
            a[key],b[key]=b[key],a[key]
    elif name=='balanced_change' and all(k in fields for k in ('discount','tax')):
        for k in ('discount','tax'):
            fields[k]['value']=str(Decimal(fields[k]['value'])+1)
    elif name=='dropped_sign':
        value=next((c for r in rows for c in r['cells'] if c['data_type']=='money' and (c.get('value') or '').startswith('-')),None)
        if value is None:
            raise ValueError('No negative amount in this document')
        value['value']=value['value'][1:]
    elif name=='repeated_amount':
        by_value={}
        for row in rows:
            for cell in row['cells']:
                if cell['field']!='amount' or cell.get('value') is None:
                    continue
                old=by_value.setdefault(cell['value'],cell)
                if old is not cell and old['bbox']!=cell['bbox']:
                    old.update(bbox=cell['bbox'],page=cell['page'])
                    return data
        raise ValueError('No repeated amount in this document')
    elif target and name in {'changed_digit','shifted_decimal','wrong_currency','wrong_page','shifted_box','oversized_box','out_of_bounds'}:
        if name=='changed_digit':
            target['value']=str(Decimal(target['value'])+1)
        elif name=='shifted_decimal':
            target['value']=str(Decimal(target['value'])*10)
        elif name=='wrong_currency':
            target['currency']='EUR' if target.get('currency')!='EUR' else 'USD'
        elif name=='wrong_page':
            if data['page_count']<2:
                raise ValueError('Select a multipage document')
            first_page = target['page']
            target['page']=1 if first_page>1 else 2
        elif name=='shifted_box':
            target['bbox']=[.71,.9,.81,.92]
        elif name=='oversized_box':
            x0,y0,x1,y1=target['bbox']
            target['bbox']=[max(0,x0-.06),max(0,y0-.05),min(1,x1+.06),min(1,y1+.05)]
        elif name=='out_of_bounds':
            target['bbox']=[-.1,.2,.4,.3]
    else:
        raise ValueError('This scenario is unavailable for the selected document')
    return data

def available(data):
    for name,label in SCENARIOS.items():
        try:
            mutate(data,name)
        except ValueError:
            continue
        yield {'id':name,'label':label}
