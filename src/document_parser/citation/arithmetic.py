"""Arithmetic over submitted values, with source verification tracked separately."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from .report import Equation

def submitted_number(value):
    import re
    if not isinstance(value, str) or not re.fullmatch(r'-?[0-9]{1,30}(?:\.[0-9]{1,12})?', value):
        raise ValueError('Invalid decimal string')
    return Decimal(value)

def equations(kind, fields, rows, citations, complete, currency):
    output = []
    verified = {c.subject for c in citations if c.status == 'pass'}
    precision = Decimal('1') if currency == 'JPY' else Decimal('.01')

    def compare(name, expression, pairs, target, calculate):
        all_fields = [value for _,value in pairs] + [target]
        operands = {key:f.value for key,f in pairs if f is not None and f.value is not None}
        try:
            if not currency or any(f is None or f.status != 'extracted' or
                                   (f.data_type == 'money' and f.currency != currency) for f in all_fields):
                raise ValueError('Missing operand or unresolved/mixed currency')
            with localcontext() as context:
                context.prec = 100
                expected = calculate([submitted_number(f.value) for _,f in pairs])
                expected = expected.quantize(precision, rounding=ROUND_HALF_UP)
                reported = submitted_number(target.value)
                difference = reported - expected
        except (ValueError, InvalidOperation):
            output.append(Equation(subject=name, expression=expression, operands=operands,
                                   status='needs_review', code='arithmetic_unavailable',
                                   detail='Required operands or currency could not be resolved.'))
            return
        if not difference:
            status, code, detail = 'pass', 'arithmetic_match', 'Submitted operands reconcile.'
        elif complete and all(f.id in verified for f in all_fields):
            status, code, detail = 'fail', 'source_inconsistency', 'Verified source values do not reconcile.'
        else:
            status, code, detail = 'fail', 'unverified_arithmetic_mismatch', 'Submitted values do not reconcile; source evidence or completeness remains unresolved.'
        output.append(Equation(subject=name, expression=expression, operands=operands,
                               status=status, code=code, detail=detail, expected=str(expected),
                               reported=str(reported), difference=str(difference)))

    def row_amounts(key='amount'):
        return [(f'row {i+1}', row.get(key)) for i,row in enumerate(rows)]

    if not rows:
        output.append(Equation(subject='table', expression='Table totals', status='needs_review',
                               code='arithmetic_unavailable', detail='No submitted table rows.'))
        return output

    if kind == 'invoice':
        for i,row in enumerate(rows,1):
            compare(f'line {i}', 'quantity × unit price − line discount',
                    [(key,row.get(key)) for key in ('quantity','unit_price','line_discount')],
                    row.get('amount'), lambda xs:xs[0]*xs[1]-xs[2])
        compare('subtotal', 'sum of line amounts', row_amounts(), fields.get('subtotal'), sum)
        compare('invoice total', 'subtotal − invoice discount + tax',
                [(k,fields.get(k)) for k in ('subtotal','discount','tax')], fields.get('invoice_total'),
                lambda xs:xs[0]-xs[1]+xs[2])
    elif kind == 'statement':
        opening = [('opening balance', fields.get('opening_balance'))]
        amounts = row_amounts()
        for index,row in enumerate(rows,1):
            compare(f'running balance {index}', 'opening balance + signed transactions through this row',
                    opening+amounts[:index], row.get('balance'), sum)
        compare('total credits', 'sum of positive transactions', amounts, fields.get('credits'),
                lambda xs:sum(x for x in xs if x>0))
        compare('total debits', 'absolute sum of negative transactions', amounts, fields.get('debits'),
                lambda xs:-sum(x for x in xs if x<0))
        compare('closing balance', 'opening balance + signed transactions', opening+amounts,
                fields.get('closing_balance'), sum)
        compare('summary closing balance', 'opening balance + credits − debits',
                opening+[('credits',fields.get('credits')),('debits',fields.get('debits'))],
                fields.get('closing_balance'), lambda xs:xs[0]+xs[1]-xs[2])
    elif kind == 'contract':
        compare('contract value', 'sum of scheduled payments', row_amounts(), fields.get('contract_value'), sum)
    return output
