"""Independent PDF observations, in visible-page points."""
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property
from pathlib import Path
import re
import unicodedata

import pymupdf as fitz
import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output

LABELS = {
    'subtotal': ('subtotal', 'net amount'), 'discount': ('invoice discount',),
    'tax': ('vat', 'consumption tax', 'tax'),
    'invoice_total': ('total due', 'amount payable', 'invoice total'),
    'opening_balance': ('opening balance', 'starting balance'),
    'closing_balance': ('closing balance', 'ending balance'),
    'credits': ('total credits',), 'debits': ('total debits',),
    'contract_value': ('contract value', 'total consideration'),
}
HEADERS = {
    'description': ('description', 'milestone'), 'quantity': ('qty', 'quantity'),
    'unit_price': ('unit price',), 'line_discount': ('discount',), 'amount': ('amount',),
    'date': ('date', 'due date'), 'balance': ('balance',),
}
TABLE_FIELDS = {
    'invoice': {'description', 'quantity', 'unit_price', 'line_discount', 'amount'},
    'statement': {'description', 'date', 'amount', 'balance'},
    'contract': {'description', 'date', 'amount'},
}
NUMERIC = set(LABELS) | {'quantity','unit_price','line_discount','amount','balance'}
CODES = {'USD','EUR','GBP','JPY'}
SYMBOLS = {'$':'USD', '€':'EUR', '£':'GBP', '¥':'JPY'}

def canonical(value):
    return ' '.join(unicodedata.normalize('NFKC', value).replace('−', '-').casefold().split())

def numeric_body(value):
    raw = canonical(value).upper()
    negative = raw.startswith('(') and raw.endswith(')')
    if negative:
        raw = raw[1:-1].strip()
    codes = set(re.findall(r'\b(?:USD|GBP|EUR|JPY)\b', raw))
    codes.update(code for s, code in SYMBOLS.items() if s in raw)
    raw = re.sub(r'\b(?:USD|GBP|EUR|JPY)\b|[$€£¥]', '', raw).strip()
    if negative and raw.startswith(('-', '+')):
        raise ValueError('Conflicting signs')
    if negative:
        raw = '-' + raw
    raw = re.sub(r'^([+-]) +', r'\1', raw)
    return raw, codes

def decimal_value(value, decimal_mark=None):
    raw, _ = numeric_body(value)
    if not re.fullmatch(r'[+-]?\d[\d., ]*', raw, re.ASCII):
        raise ValueError('Unreadable numeric token')
    options = []
    for mark in (decimal_mark,) if decimal_mark else ('.', ','):
        grouping = ',' if mark == '.' else '.'
        integer, sep, fraction = raw.partition(mark)
        if sep and not re.fullmatch(r'\d+', fraction, re.ASCII):
            continue
        sep_pattern = f'[{re.escape(grouping)} ]'
        if not re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:' + sep_pattern + r'\d{3})+)', integer, re.ASCII):
            continue
        options.append(Decimal(re.sub(sep_pattern, '', integer) + ('.' + fraction if sep else '')))
    if len(set(options)) != 1:
        raise ValueError('Unresolved number format')
    return options[0]

@dataclass
class Token:
    text: str
    box: fitz.Rect
    confidence: float = 100

def merged(tokens):
    rect = fitz.Rect(tokens[0].box)
    for token in tokens[1:]:
        rect |= token.box
    return Token(' '.join(t.text for t in tokens), rect, min(t.confidence for t in tokens))

def group_lines(tokens):
    lines = []
    for token in sorted(tokens, key=lambda t: (center_y(t.box), t.box.x0)):
        if lines and abs(center_y(lines[-1][0].box) - center_y(token.box)) <= 4:
            lines[-1].append(token)
        else:
            lines.append([token])
    return [sorted(line, key=lambda t: t.box.x0) for line in lines]

def center_y(rect):
    return (rect.y0 + rect.y1) / 2

def numeric_tokens(tokens, mark):
    """Use complete printed tokens, so clipping a minus or decimal cannot turn it into another number."""
    found = []
    for index, token in enumerate(tokens):
        for length in (3, 2, 1):
            span = tokens[index:index+length]
            if len(span) != length or any(b.box.x0 - a.box.x1 > 4 for a,b in zip(span, span[1:])):
                continue
            candidate = merged(span)
            try:
                amount = decimal_value(candidate.text, mark)
            except ValueError:
                continue
            if not any(token.box in other.box for other, _ in found):
                found.append((candidate, amount))
            break
    return found

def ocr(image, mode, xy=(0, 0), scale=3):
    data = pytesseract.image_to_data(image, lang='eng', config=f'--psm {mode}',
                                    output_type=Output.DICT, timeout=35)
    tokens = []
    for idx, word in enumerate(data['text']):
        if not word.strip():
            continue
        left, top, width, height = (data[key][idx] / scale for key in ('left','top','width','height'))
        rect = fitz.Rect(xy[0]+left, xy[1]+top, xy[0]+left+width, xy[1]+top+height)
        tokens.append(Token(word, rect, float(data['conf'][idx])))
    return tokens

class SourcePage:
    def __init__(self, page, plumber_page):
        self.page = page
        self.rect = page.rect
        self.scale = 3
        self.native = self._native_tokens(plumber_page)

    def _native_tokens(self, plumber_page):
        # pdfplumber words are assembled from positioned PDF characters. Its display
        # coordinates already account for /Rotate; subtract the visible crop origin.
        media,crop = self.page.mediabox,self.page.cropbox
        left,top,right,bottom = crop.x0-media.x0,crop.y0,crop.x1-media.x0,crop.y1
        offsets = {0:(left,top),90:(media.height-bottom,left),
                   180:(media.width-right,media.height-bottom),270:(top,media.width-right)}
        x,y=offsets[self.page.rotation]
        x+=plumber_page.mediabox[0]
        y+=plumber_page.mediabox[1]
        tokens = []
        for word in plumber_page.extract_words(x_tolerance=2, y_tolerance=3):
            box = fitz.Rect(word['x0']-x, word['top']-y, word['x1']-x, word['bottom']-y)
            if not (box & self.rect).is_empty:
                tokens.append(Token(word['text'], box))
        return tokens

    @cached_property
    def image(self):
        pix = self.page.get_pixmap(matrix=fitz.Matrix(self.scale,self.scale), alpha=False)
        return Image.frombytes('RGB', (pix.width,pix.height), pix.samples)

    @cached_property
    def visual(self):
        return ocr(self.image, 6, scale=self.scale)

    @cached_property
    def lines(self):
        return group_lines(self.native or self.visual)

    def crop(self, box, padding=0):
        clip = fitz.Rect(box.x0-padding, box.y0-padding, box.x1+padding, box.y1+padding) & self.rect
        pixels = tuple(round(v*self.scale) for v in clip)
        return self.image.crop(pixels), (pixels[0]/self.scale, pixels[1]/self.scale)

    def scan_crops(self, boxes):
        """OCR the enlarged strips together to avoid one Tesseract process per field."""
        strips = [self.crop(box, 3) for box in boxes]
        if not strips:
            return []
        findings = [None] * len(strips)
        for start in range(0, len(strips), 50):
            chunk = strips[start:start+50]
            height = max(im.height for im, _ in chunk) + 28
            atlas = Image.new('L', (max(im.width for im, _ in chunk)+28, height*len(chunk)), 255)
            for index, (im, _) in enumerate(chunk):
                atlas.paste(ImageOps.autocontrast(im.convert('L')), (14, height*index+14))
            passes = [ocr(atlas, mode, scale=1) for mode in (6,11)]
            for index, (_, xy) in enumerate(chunk):
                translated = []
                offset = height*index
                for tokens in passes:
                    local = []
                    for token in tokens:
                        if offset <= center_y(token.box) < offset+height:
                            x0,y0,x1,y1=token.box
                            box = fitz.Rect(xy[0]+(x0-14)/self.scale, xy[1]+(y0-offset-14)/self.scale,
                                            xy[0]+(x1-14)/self.scale, xy[1]+(y1-offset-14)/self.scale)
                            local.append(Token(token.text,box,token.confidence))
                    translated.append(local)
                findings[start+index] = translated
        return findings

def document_format(pages):
    marks = set()
    codes = set()
    titles = set()
    seen_labels = set()
    for page in pages:
        for line in page.lines:
            text = canonical(merged(line).text)
            if text in ('invoice','account statement','services agreement'):
                titles.add({'invoice':'invoice','account statement':'statement','services agreement':'contract'}[text])
            if ':' in text:
                seen_labels.add(text.split(':',1)[0].strip())
            match = re.match(r'currency\s*:\s*(USD|EUR|GBP|JPY)\b', text.upper(), re.I)
            if match:
                codes.add(match[1].upper())
            for token in line:
                raw,_ = numeric_body(token.text)
                suffix = re.fullmatch(r'[+-]?\d[\d., ]*([.,])\d{2}',raw)
                if suffix:
                    marks.add(suffix[1])
    signatures = {
        'invoice': ({'invoice number','invoice no.'}, {'bill to','customer'}),
        'statement': ({'account number'}, {'opening balance','starting balance'}),
        'contract': ({'agreement number'}, {'contract value','total consideration'}),
    }
    if not titles:
        titles = {kind for kind,pairs in signatures.items()
                  if all(seen_labels & alternatives for alternatives in pairs)}
    currency = next(iter(codes)) if len(codes)==1 else None
    # A zero minor-unit convention plus a visible grouping separator can identify
    # grouped JPY integers without treating currency as a locale selector.
    if not marks and currency == 'JPY':
        groupings = set()
        for page in pages:
            for line in page.lines:
                for token in line:
                    match = re.fullmatch(r'[+-]?\d{1,3}([,.])\d{3}(?:\1\d{3})*', numeric_body(token.text)[0])
                    if match:
                        groupings.add(match[1])
        if len(groupings)==1:
            marks.add('.' if ',' in groupings else ',')
    return (next(iter(titles)) if len(titles)==1 else None,
            currency, next(iter(marks)) if len(marks)==1 else None)

def page_rows(page, kind):
    """Find rows below supported source headers, even when some cells are unreadable."""
    columns = None
    rows = []
    uncertain = False
    keys = TABLE_FIELDS.get(kind, set())
    for line in page.lines:
        text = canonical(merged(line).text)
        header = []
        index = 0
        while index < len(line):
            match = None
            for length in (2,1):
                span = line[index:index+length]
                if len(span)!=length:
                    continue
                label = canonical(merged(span).text)
                key = next((k for k in keys if label in HEADERS[k]),None)
                if key:
                    match = (key, span[0].box.x0)
                    index += length
                    break
            if match:
                header.append(match)
            else:
                index += 1
        if {key for key,_ in header} == keys and keys:
            columns = header
            continue
        if not columns:
            continue
        if ':' in text or re.match(r'^(?:[0-9]+\. |please review|synthetic benchmark)', text) or re.search(r'\| page \d+$',text):
            columns = None
            continue
        assigned = {}
        for token in line:
            eligible = [(key,x) for key,x in columns if token.box.x0 >= x-7]
            if eligible:
                assigned.setdefault(eligible[-1][0], []).append(token)
        if assigned.keys() >= keys:
            rows.append({key:merged(tokens) for key,tokens in assigned.items()})
        else:
            uncertain = True
    return rows, uncertain
