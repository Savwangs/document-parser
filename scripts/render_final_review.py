from pathlib import Path
import fitz
from PIL import Image,ImageDraw
pages=[]
for p in sorted(Path('outputs/dataset').glob('*.pdf')):
 d=fitz.open(p)
 for page in d:
  if page.get_text().strip() and page.number==0: continue
  pix=page.get_pixmap(matrix=fitz.Matrix(.7,.7),alpha=False)
  pages.append((p.stem+f'-{page.number+1}',Image.frombytes('RGB',[pix.width,pix.height],pix.samples)))
for start in range(0,len(pages),12):
 sheet=Image.new('RGB',(1720,1770),'#ddd'); draw=ImageDraw.Draw(sheet)
 for j,(name,im) in enumerate(pages[start:start+12]):
  x=j%4*430;y=j//4*590;sheet.paste(im,(x,y+20));draw.text((x,y),name,fill='black')
 sheet.save(f'work/final-{start//12}.png')
print(len(pages))
