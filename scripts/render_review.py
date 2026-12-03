from pathlib import Path
from PIL import Image,ImageDraw
import subprocess,json
pages=[]; issues=[]
for p in sorted(Path('work/clean').glob('*.pdf')):
    prefix=Path('work/rendered')/p.stem
    subprocess.run(['pdftoppm','-scale-to','650','-png',str(p),str(prefix)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for p in sorted(Path('work/rendered').glob('*.png')):
    pages.append(p)
for start in range(0,len(pages),9):
    sheet=Image.new('RGB',(1530,2070),'#dddddd'); draw=ImageDraw.Draw(sheet)
    for i,p in enumerate(pages[start:start+9]):
        im=Image.open(p); im.thumbnail((500,650)); x=(i%3)*510;y=(i//3)*690
        sheet.paste(im,(x,y+25)); draw.text((x+5,y+5),p.stem,fill='black')
    sheet.save(f'work/sheet-{start//9:02}.png')
print('Rendered pages:',len(pages))
