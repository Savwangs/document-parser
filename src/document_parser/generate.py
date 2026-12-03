"""Deterministic business fixtures; never imported by parser."""
import io,json,math
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
import fitz
from PIL import Image,ImageFilter,ImageEnhance
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

D=Decimal
ROOT=Path('outputs')
def write_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(data,indent=2)+'\n')
def generate():
    manifest=[]
    for kind,count,families in [('invoice',30,5),('statement',20,4),('contract',10,2)]:
        for i in range(count):
            family=i//(count//families); slot=i%(count//families)
            quality=['native','native','native','clean_scan','degraded_scan'][i%5] if kind!='invoice' else ['native','native','native','native','clean_scan','degraded_scan'][slot]
            # Exact 60/20/20 split, independent of layout family.
            quality='native' if i%5<3 else 'clean_scan' if i%5==3 else 'degraded_scan'
            currency=['USD','GBP','EUR','JPY'][i%4]; precision=D('1') if currency=='JPY' else D('.01')
            def quant(v): return D(v).quantize(precision,rounding=ROUND_HALF_UP)
            def fmt(v):
                s=f'{quant(v):,.0f}' if currency=='JPY' else f'{quant(v):,.2f}'
                if currency=='EUR': s=s.replace(',','X').replace('.',',').replace('X','.')
                return '('+s[1:]+')' if s.startswith('-') and i%2 else s
            ident=f'{kind}-{i+1:03}'; path=ROOT/'dataset'/f'{ident}.pdf'; clean=Path('work/clean')/path.name
            clean.parent.mkdir(parents=True,exist_ok=True)
            c=canvas.Canvas(str(clean),pagesize=(612,792),invariant=1); c.setTitle(ident)
            truth=[]; page=1; accent=['#17324D','#285A53','#563D63','#3B4656','#6E4C30'][family]; left=42+family*3
            def text(x,y,s,size=10,bold=False):
                c.setFont('Helvetica-Bold' if bold else 'Helvetica',size); c.setFillColorRGB(.12,.16,.2); c.drawString(x,792-y,s)
            def record(field,val,x,y,raw,dtype='text',row=None):
                text(x,y,raw)
                box=[x/612,(y-10*.718)/792,(x+stringWidth(raw,'Helvetica',10))/612,(y+10*.207)/792]
                truth.append(dict(id=f'{row}.{field}' if row else field,field=field,value=str(val),data_type=dtype,currency=currency if dtype=='money' else None,page=page,bbox=box,row=row))
            def header():
                c.setFillColor(accent); c.rect(0,742,612,50,fill=1,stroke=0)
                c.setFillColorRGB(1,1,1); c.setFont('Helvetica-Bold',18); c.drawString(left,760,{'invoice':'INVOICE','statement':'ACCOUNT STATEMENT','contract':'SERVICES AGREEMENT'}[kind])
                text(left,70,'NORTHBRIDGE  /  BUSINESS SERVICES',11,True)
                text(left,86,'Fictional sample - not valid for payment',8)
                text(left,758,f'{ident.upper()}  |  Page {page}',8)
                text(left,772,'Synthetic benchmark document. All parties and account details are fictional.',7)
            def field(label,key,val,y,dtype='text'):
                text(left,y,label+':',10,True); raw=fmt(val) if dtype=='money' else str(val)
                record(key,val,left+150,y,raw,dtype)
            def newpage():
                nonlocal page
                c.showPage(); page+=1; header()
            header()
            field('Currency','currency',currency,108)
            if kind=='invoice':
                field('Invoice no.' if family%2 else 'Invoice number','invoice_number',f'NB-2026-{i+1:04}',128)
                field('Date issued' if family%2 else 'Invoice date','invoice_date','2026-11-01',148,'date')
                field('Supply date','supply_date','2026-10-31',168,'date'); field('Due date','due_date','2026-12-01',188,'date')
                field('Issued by' if family%2 else 'Supplier','supplier','Northbridge Services Ltd',208)
                text(left+150,222,{'USD':'10 Example Avenue, Portland, OR','GBP':'10 Example Road, Bristol, UK','EUR':'10 Beispielstrasse, Berlin, Germany','JPY':'10 Example Street, Tokyo, Japan'}[currency],9)
                field('Bill to','customer','Harbor Research Ltd',242); text(left+150,256,'22 Sample Lane - Accounts Payable',9)
                text(left,278,{'USD':'Non-taxable professional services; tax charged: 0%.','GBP':'VAT registration: GB000000000 (fictional); VAT rate: 20%.','EUR':'VAT registration: DE000000000 (fictional); VAT rate: 19%.','JPY':'Registration: T0000000000000 (fictional); consumption tax: 10%.'}[currency],9)
                labels=[('Description','description',left),('Qty','quantity',280),('Unit price','unit_price',325),('Discount','line_discount',415),('Amount','amount',505)]
                if family==4: labels=[('Description','description',left),('Unit price','unit_price',280),('Qty','quantity',370),('Discount','line_discount',415),('Amount','amount',505)]
                data=[]; subtotal=D(0)
                for j in range(28 if i%3==0 else 6):
                    qty=D(j%3+1); price=quant((i%5+1)*100+(j%4)*25); discount=quant(5 if j%3==0 else 0); amount=quant(qty*price-discount); subtotal+=amount
                    data.append(dict(description=['Research support','Data preparation','Review services','Technical support'][j%4],quantity=str(qty),unit_price=str(price),line_discount=str(discount),amount=str(amount)))
                y=310
            elif kind=='statement':
                field('Account number','account_number',f'0000-4821-{i+1000}',130); field('Account holder','account_holder','Harbor Research Ltd',152)
                field('Period start','period_start','2026-11-01',174,'date'); field('Period end','period_end','2026-11-30',196,'date')
                opening=quant(15000+i*100); field('Starting balance' if family%2 else 'Opening balance','opening_balance',opening,220,'money')
                labels=[('Date','date',left),('Description','description',145),('Amount','amount',395),('Balance','balance',500)]
                data=[]; balance=opening; credits=D(0); debits=D(0)
                for j in range(30 if i%3==0 else 8):
                    amount=quant(500 if j%3==0 else -125 if j%3==1 else -25); balance+=amount
                    credits+=max(amount,D(0)); debits+=max(-amount,D(0))
                    data.append(dict(date=f'2026-11-{j+1:02}',description=['Client deposit','Supplier transfer','Service charge'][j%3],amount=str(amount),balance=str(balance)))
                y=260
            else:
                field('Agreement number','contract_number',f'SA-2026-{i+1:03}',130); field('Effective date','effective_date','2026-11-01',152,'date')
                field('Provider','provider','Northbridge Services Ltd',174); field('Client','client','Harbor Research Ltd',196)
                text(left,230,'1. Scope of services',12,True)
                text(left,250,'The Provider will deliver research, data preparation and a written review.',10)
                text(left,268,'The Client will supply source material and review each deliverable within ten days.',10)
                text(left,300,'2. Fees and payment',12,True)
                total=quant(12000+i*400); field('Total consideration' if family else 'Contract value','contract_value',total,322,'money')
                text(left,344,'Amounts are fixed fees; no additional tax or interest is charged in this fixture.',9)
                text(left,362,'Invoices are payable within thirty days of the due date shown below.',10)
                labels=[('Milestone','description',left),('Due date','date',340),('Amount','amount',500)]
                data=[dict(description=(['Mobilization','Draft delivery','Final acceptance'][j] if family==0 else f'Installment {j+1}'),date=f'2027-0{j+1}-01',amount=str(quant(total/4) if j<2 else total-2*quant(total/4))) for j in range(3)]
                y=400
            def table_header(y):
                c.setFillColorRGB(.92,.94,.96); c.rect(left-4,792-y-6,574-left,23,fill=1,stroke=0)
                for label,key,x in labels: text(x,y,label,9,True)
            table_header(y); y+=25
            for j,row in enumerate(data):
                if y>650: newpage(); y=130; text(left,100,'Schedule continued' if kind=='contract' else 'Transactions continued' if kind=='statement' else 'Line items continued',10,True); table_header(y); y+=25
                rid=f'row-{j+1:03}'
                for _,key,x in labels:
                    dtype='money' if key in ('unit_price','line_discount','amount','balance') else 'decimal' if key=='quantity' else 'date' if key=='date' else 'text'
                    raw=fmt(row[key]) if dtype=='money' else row[key]; record(key,row[key],x,y,raw,dtype,rid)
                c.setStrokeColorRGB(.85,.87,.89); c.line(left,792-y-7,565,792-y-7); y+=22
            if y>540: newpage(); y=120
            y+=20
            if kind=='invoice':
                disc=quant(20); base=subtotal-disc; rate={'USD':D(0),'GBP':D('.20'),'EUR':D('.19'),'JPY':D('.10')}[currency]; tax=quant(base*rate)
                for label,key,v in [('Subtotal','subtotal',subtotal),('Invoice discount','discount',disc),('VAT' if currency in ('EUR','GBP') else 'Consumption tax' if currency=='JPY' else 'Tax','tax',tax),('Amount payable' if family%2 else 'Total due','invoice_total',base+tax)]: field(label,key,v,y,'money'); y+=23
                text(left,y+15,'Terms: Net 30. Tax calculated on net subtotal after invoice discount.',9)
            elif kind=='statement':
                for label,key,v in [('Total credits','credits',credits),('Total debits','debits',debits),('Ending balance' if family%2 else 'Closing balance','closing_balance',balance)]: field(label,key,v,y,'money'); y+=23
                text(left,y+15,'Please review transactions and report discrepancies within 30 days.',9)
            else:
                for title,body in [('3. Acceptance','Deliverables are accepted after written approval by the Client.'),('4. Confidentiality','Both parties will protect non-public materials received under this agreement.'),('5. Termination','Either party may terminate on thirty days written notice; accrued fees remain due.')]:
                    text(left,y,title,11,True); text(left,y+18,body,9); y+=45
                text(left,y+8,'Provider signature: __________________    Client signature: __________________',9)
            c.save()
            source=fitz.open(clean)
            if quality=='native': path.write_bytes(clean.read_bytes())
            else:
                out=fitz.open()
                for p in source:
                    pix=p.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False); im=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
                    if quality=='degraded_scan':
                        im=ImageEnhance.Contrast(im.filter(ImageFilter.GaussianBlur(.65))).enhance(.65)
                        # Rotate by 180 degrees: exact geometry transform and realistic upside-down scan.
                        if i%2:
                            im=im.transpose(Image.Transpose.ROTATE_180)
                            for f in truth:
                                if f['page']==p.number+1:
                                    a,b,cx,d=f['bbox']; f['bbox']=[1-cx,1-d,1-a,1-b]
                    buf=io.BytesIO(); im.save(buf,format='JPEG',quality=55 if quality=='degraded_scan' else 90)
                    dest=out.new_page(width=612,height=792); dest.insert_image(dest.rect,stream=buf.getvalue())
                out.save(path,deflate=True); out.close()
            write_json(ROOT/'ground-truth'/f'{ident}.json',{'document_type':kind,'fields':truth,'relationships':{'invoice':'sum(quantity * unit_price - line_discount) - discount + tax = invoice_total','statement':'opening_balance + credits - debits = closing_balance','contract':'sum(payment amounts) = contract_value'}[kind]})
            manifest.append(dict(document_id=ident,file=path.name,document_type=kind,layout=f'{kind}-{family+1}',quality=quality,currency=currency,split='held_out' if family==families-1 else 'development',pages=len(source)))
            source.close()
    write_json(ROOT/'dataset'/'manifest.json',manifest)
