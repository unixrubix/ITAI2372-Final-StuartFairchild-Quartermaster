import re
import cv2
import numpy as np
import pytesseract
from PIL import Image

MAC = r'(?:[A-F0-9]{12}|(?:[A-F0-9]{2}[:-]){5}[A-F0-9]{2})'
FIELDS = ['room','device_id','manufacturer','model','serial_number']

def extract(text):
    out={k:'' for k in FIELDS}; out['mac_addresses']=[]
    for key,pattern in {'serial_number':r'\b(?:S\s*/?\s*N|SERIAL(?:\s+NUMBER)?)\s*[:#-]?\s*([A-Z0-9][A-Z0-9-]{3,})', 'model':r'\bMODEL\s*[:#-]?\s*([A-Z0-9][A-Z0-9-]+)', 'room':r'^\s*ROOM\s*:\s*(.+)', 'device_id':r'^\s*DEVICE(?:\s+ID)?\s*:\s*(.+)'}.items():
        m=re.search(pattern,text,re.I|re.M)
        if m: out[key]=m.group(1).strip()
    for m in re.finditer(r'\b(MAC\s*\d*)\s*[:#-]?\s*('+MAC+r')(?![A-F0-9])',text,re.I):
        out['mac_addresses'].append({'label':re.sub(r'\s','',m.group(1)).upper(),'value':m.group(2).upper()})
    m=re.search(r'\b(CRESTRON|EXTRON|BIAMP|QSC|Q-SYS|SHURE|SENNHEISER|SONY|SAMSUNG|LG)\b',text,re.I)
    if m: out['manufacturer']=m.group(1)
    if not out['model']:
        m=re.search(r'\bDM-NVX-[A-Z0-9-]+\b',text,re.I)
        if m: out['model']=m.group()
    return out

import os
import logging
from collections import defaultdict
log=logging.getLogger('gunicorn.error')

def variants(gray):
    scale=min(3,max(1,900/max(gray.shape)))
    g=cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
    c=cv2.createCLAHE(2.0,(8,8)).apply(g)
    sharp=cv2.addWeighted(c,1.6,cv2.GaussianBlur(c,(0,0),1),-.6,0)
    return [g,sharp,cv2.adaptiveThreshold(c,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,31,9),255-sharp]

def ocr_lines(im):
    d=pytesseract.image_to_data(im,config='--oem 3 --psm 11',output_type=pytesseract.Output.DICT,timeout=10)
    groups=defaultdict(list)
    for i,t in enumerate(d['text']):
        conf=float(d['conf'][i]); t=t.strip()
        if t and conf>=float(os.getenv('OCR_MIN_CONFIDENCE','55')):
            groups[tuple(d[k][i] for k in ('block_num','par_num','line_num'))].append((t,conf,d['left'][i],d['top'][i],d['width'][i],d['height'][i]))
    lines=[]
    for words in groups.values():
        text=' '.join(w[0] for w in words)
        if len(text)<3 or not any(c.isalnum() for c in text): continue
        lines.append((text,sum(w[1] for w in words)/len(words),(min(w[2] for w in words),min(w[3] for w in words),max(w[2]+w[4] for w in words),max(w[3]+w[5] for w in words))))
    return lines

_paddle=None
def paddle_text(image):
    global _paddle
    if _paddle is None:
        from paddleocr import PaddleOCR
        _paddle=PaddleOCR(lang='en',device='cpu',use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=True)
    result=_paddle.predict(cv2.cvtColor(image,cv2.COLOR_GRAY2BGR))
    return '\n'.join(t for page in result for t,c in zip(page['rec_texts'],page['rec_scores']) if c>=.65)

def recognize(crops, progress=lambda s:None, tess=True, paddle=False, barcode=True):
    import zxingcpp
    texts=[]; codes=[]; warnings=[]; named=[]; evidence=[]; paddle_failed=False
    for i,im in enumerate(crops):
        progress(f'Label {i+1}/{len(crops)}: barcode and OCR')
        gray=cv2.cvtColor(np.asarray(im),cv2.COLOR_RGB2GRAY)
        vs=variants(gray); best=[]; bestscore=-1; bestimage=vs[0]
        for angle in ((0,90,180,270) if tess else ()):
            rotated=np.rot90(vs[0],angle//90).copy()
            try: lines=ocr_lines(rotated)
            except RuntimeError: continue
            score=sum(len(t)*c/100 for t,c,_ in lines)
            if score>bestscore: bestscore=score; best=lines; bestimage=rotated; bestangle=angle
        if bestscore>=0:
            for v in vs[1:]:
                rotated=np.rot90(v,bestangle//90).copy()
                try: lines=ocr_lines(rotated)
                except RuntimeError: continue
                score=sum(len(t)*c/100 for t,c,_ in lines)
                if score>bestscore: bestscore=score; best=lines; bestimage=rotated
        text='\n'.join(t for t,_,_ in best); texts.append(text)
        if paddle and not paddle_failed:
            try:
                pt=paddle_text(bestimage if tess else vs[0])
                if pt and pt!=text: texts.append(pt)
            except Exception as exc: paddle_failed=True; warnings.append('PaddleOCR unavailable: '+str(exc)); log.warning('PaddleOCR failed: %s',exc)
        evidence.append(f'Label {i+1}: '+ '; '.join(f'{t} ({c:.0f}%)' for t,c,_ in best))
        # Decode native image, enhanced image and overlapping strips (quiet zone padding).
        sources=[gray,*vs,bestimage]
        h,w=gray.shape
        for y in range(0,h,max(1,h//4)):
            strip=gray[max(0,y-h//8):min(h,y+h//2),:]
            if strip.size: sources.append(cv2.copyMakeBorder(strip,20,20,20,20,cv2.BORDER_CONSTANT,value=255))
        for source in (sources if barcode else []):
            for b in zxingcpp.read_barcodes(source):
                value=b.text.strip()
                if value and value not in codes: codes.append(value)
        # Associate only nearby explicitly printed interface names, in the same coordinate space.
        for b in (zxingcpp.read_barcodes(bestimage) if barcode else []):
            value=b.text.strip().upper()
            if not re.fullmatch(MAC,value): continue
            p=b.position; pts=[p.top_left,p.top_right,p.bottom_left,p.bottom_right]
            x0,x1=min(p.x for p in pts),max(p.x for p in pts); y0,y1=min(p.y for p in pts),max(p.y for p in pts)
            near=[]
            for t,c,(a,d,e,f) in best:
                m=re.search(r'\bMAC\s*(\d+)\b',t,re.I)
                if m and min(e,x1)>max(a,x0) and min(abs(f-y0),abs(d-y1))<max(15,2*(f-d)):
                    near.append('MAC'+m.group(1))
            if len(set(near))==1: named.append({'label':near[0],'value':value})
    result=extract('\n'.join(texts)); result['mac_addresses']=list({(m['label'],m['value']):m for m in named+result['mac_addresses']}.values())
    def raw(v): return re.sub('[:-]','',v).upper()
    decoded={raw(c) for c in codes if re.fullmatch(MAC,c,re.I)}
    # Preserve printed identifiers independently of barcode availability.
    if not result['serial_number']:
        candidates=[c for c in codes if re.fullmatch(r'[A-Z0-9-]{8,30}',c,re.I) and not re.fullmatch(MAC,c,re.I)]
        if candidates: warnings.append('Unassigned identifier barcode(s): '+', '.join(candidates))
    # Keep barcode candidates visible for review; never infer their field from length alone.
    for c in sorted(decoded-{raw(m['value']) for m in result['mac_addresses']}):
        warnings.append('Decoded MAC without verified interface: '+c)
        result['mac_addresses'].append({'label':'MAC','value':c})
    for label in {m['label'] for m in result['mac_addresses']}:
        if label!='MAC' and len({raw(m['value']) for m in result['mac_addresses'] if m['label']==label})>1: warnings.append(label+': conflicting readings; verify manually')
    return result,texts,codes,warnings
