import json
from pathlib import Path
refs={
'uk':{'url':'https://www.gov.uk/invoicing-and-taking-payment-from-customers/invoices-what-they-must-include','section':'Invoices: required information','features':['supplier/customer identity','invoice and supply dates','line descriptions','tax and total']},
'eu':{'url':'https://taxation-customs.ec.europa.eu/taxation/vat/vat-businesses/invoicing_en','section':'What information must a VAT invoice contain?','features':['quantity and unit price','discounts','VAT rate and amount']},
'jp':{'url':'https://www.nta.go.jp/taxes/shiraberu/zeimokubetsu/shohi/keigenzeiritsu/pdf/0024006-039_01.pdf','pages':[1],'features':['issuer registration','tax base and rate','recipient']},
'ftc':{'url':'https://www.consumer.gov/sites/www.consumer.gov/files/articles/pdf/pdf-1034l-best_bank_statement_using_debit_cards.pdf','pages':[1],'features':['account and period','balance summary','dated transactions','fees']},
'doj':{'url':'https://www.govinfo.gov/content/pkg/GOVPUB-J36-PURL-LPS24677/pdf/GOVPUB-J36-PURL-LPS24677.pdf','section':'Chapter 15: Components of a Contract; Payment Schedule Exhibit','features':['scope','deliverables','payment milestones','acceptance']},
'irs':{'url':'https://www.irs.gov/pub/irs-pdf/f433d.pdf','pages':[1,4],'features':['dated installment amounts','terms','signatures'],'adaptation':'Payment timing structure only; this is a tax collection form, not a services-contract template. No IRS wording or tax collection terms copied.'}}
families=[]
for kind,n in [('invoice',5),('statement',4),('contract',2)]:
 for f in range(n):
  families.append({'layout':f'{kind}-{f+1}','references':['uk','eu','jp'] if kind=='invoice' else ['ftc'] if kind=='statement' else ['doj'] if f==0 else ['doj','irs'],'adopted_features': 'identity, dates, itemized charges, summary' if kind=='invoice' else 'account, period, transactions, running balances, summary' if kind=='statement' else 'parties, scope, consideration, payment schedule, acceptance, confidentiality, termination, signatures','variations':{'accent_index':f,'left_margin_points':42+f*3,'alternate_labels':bool(f%2),'invoice_column_reorder':kind=='invoice' and f==4,'installments':kind=='contract' and f==1},'intentional_departures':['fictional identities and original wording','English-only','unified house style','not a legal compliance specimen']})
Path('outputs/reports/references.json').write_text(json.dumps({'references':refs,'families':families},indent=2)+'\n')
