"""ROI verification; coordinates refer to the exact image sent to the model."""
import math,re,io,base64
from rules import transform
from PIL import Image,ImageDraw
import cv2,numpy as np
from recognition import paddle_text
import pytesseract


def sheet_with_map(crops):
    tiles=[]
    for i,c in enumerate(crops):
        t=c.copy(); t.thumbnail((1100,500)); tiles.append(t)
    w=max(t.width for t in tiles)+24; h=sum(t.height+32 for t in tiles)+12
    sheet=Image.new('RGB',(w,h),'#dddddd'); draw=ImageDraw.Draw(sheet); mapping=[]; y=12
    for i,t in enumerate(tiles):
        draw.text((12,y),f'Label {i+1}',fill='black'); y+=20
        sheet.paste(t,(12,y)); mapping.append((12,y,12+t.width,y+t.height,crops[i])); y+=t.height+12
    return sheet,mapping


def resolve(box, image, mapping):
    if not isinstance(box,list) or len(box)!=4: return None
    try: b=[float(x) for x in box]
    except (ValueError,TypeError): return None
    if not all(math.isfinite(x) and 0<=x<=1000 for x in b) or b[2]<=b[0] or b[3]<=b[1]: return None
    x,y,X,Y=[v*d/1000 for v,d in zip(b,[image.width,image.height]*2)]
    for a,c,A,C,native in mapping:
        if a<=(x+X)/2<=A and c<=(y+Y)/2<=C:
            if min(X,A)<=max(x,a) or min(Y,C)<=max(y,c): continue
            return native,[(max(x,a)-a)/(A-a),(max(y,c)-c)/(C-c),(min(X,A)-a)/(A-a),(min(Y,C)-c)/(C-c)]
    return None


def crop_roi(im,b,pad):
    x,y,X,Y=b; dx=(X-x)*pad; dy=(Y-y)*pad
    return im.crop((max(0,math.floor((x-dx)*im.width)),max(0,math.floor((y-dy)*im.height)),min(im.width,math.ceil((X+dx)*im.width)),min(im.height,math.ceil((Y+dy)*im.height))))


def canonical(s,field):
    return transform(s,field,'compare')


def distance(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        new=[i]
        for j,y in enumerate(b,1): new.append(min(new[-1]+1,row[j]+1,row[j-1]+(x!=y)))
        row=new
    return row[-1]


def forms(value,field):
    return [canonical(value,field)]


def compare(value,candidates,field):
    a=canonical(value,field); unique=list(dict.fromkeys(candidates))
    exact=[v for v in unique if canonical(v,field)==a]
    if exact: return 'match',exact[0]
    near=[v for v in unique if min(distance(x,canonical(v,field)) for x in forms(value,field))<=1 and len(canonical(v,field))>=4]
    return ('suggestion',near[0]) if len(near)==1 else ('review' if unique else 'unverified','')


def compatible(value,field):
    a=canonical(value,field)
    if field.startswith('MAC'): return bool(re.fullmatch(r'[0-9A-F]{12}',a))
    return bool(re.fullmatch(r'[A-Z0-9-]{4,64}',a))


def rank_codes(value,field,codes,loc=None,code_loc=None,claimed=()):
    pool=[c for c in codes if compatible(c['value'],field) and canonical(c['value'],field) not in claimed]
    def proximity(c):
        target=code_loc or loc
        if not target or c['native'] is not target[0] or c['center'] is None: return float('inf')
        x,y,X,Y=target[1]; u,v=c['center']; return math.hypot((u-(x+X)/2)*target[0].width,(v-(y+Y)/2)*target[0].height)/math.hypot(target[0].width,target[0].height)
    pool.sort(key=lambda c:(min(distance(a,canonical(c['value'],field)) for a in forms(value,field)),proximity(c)))
    unique=list(dict.fromkeys(c['value'] for c in pool)); a=canonical(value,field)
    exact=[v for v in unique if canonical(v,field)==a]
    if exact: return 'match',exact[0],pool
    near=[c for c in pool if min(distance(x,canonical(c['value'],field)) for x in forms(value,field))<=1]
    # A unique close textual candidate is a suggestion, never an automatic replacement.
    # When several candidates are plausible, require a clear spatial separation.
    vals=list(dict.fromkeys(c['value'] for c in near))
    if len(vals)==1: return 'suggestion',vals[0],pool
    if len(vals)>1:
        near.sort(key=proximity); best=near[0]; other=next(c for c in near if c['value']!=best['value'])
        if math.isfinite(proximity(best)) and proximity(best)+.03<proximity(other): return 'suggestion',best['value'],pool
    return ('review' if pool else 'unverified'),'',pool


def verify(ai,frames,mode='target',ocr=True,barcode=True,paddle=False,padding=.15,full_fallback=False,originals=(),progress=lambda s:None,tess=True):
    import zxingcpp
    records=[]; alltext=[]; warnings=[]; cache={}; codes=[]; textcache={}
    overlays=[im.copy() for im,m in frames]
    values={k:ai.get(k,'') for k in ('room','device_id','manufacturer','model','serial_number')}
    values.update({str(m.get('label','MAC')).upper():m.get('value','') for m in ai.get('mac_addresses',[]) if isinstance(m,dict)})
    hints={h.get('field'):h for h in ai.get('regions',[]) if isinstance(h,dict)}
    def areas_for(loc,other):
        areas=[]
        if mode=='target' and loc:
            native,b=loc
            for p in dict.fromkeys([0,padding,max(.35,padding)]):
                x,y,X,Y=b; dx=(X-x)*p; dy=(Y-y)*p
                rect=(max(0,math.floor((x-dx)*native.width)),max(0,math.floor((y-dy)*native.height)),min(native.width,math.ceil((X+dx)*native.width)),min(native.height,math.ceil((Y+dy)*native.height)))
                areas.append(('ROI',native,rect))
        if mode in ('target','label') and (loc or other):
            native=(loc or other)[0]; areas.append(('label',native,(0,0,native.width,native.height)))
        elif mode=='label':
            areas.extend(('label',n,(0,0,n.width,n.height)) for _,mapping in frames for *_,n in mapping)
        if mode=='full' or full_fallback: areas.extend(('full',n,(0,0,n.width,n.height)) for n in originals)
        return areas
    def decode(native,rect):
        key=(id(native),rect)
        if key in cache: return cache[key]
        gray=cv2.cvtColor(np.asarray(native.crop(rect)),cv2.COLOR_RGB2GRAY); found=[]
        for pad in (0,20):
            g=cv2.copyMakeBorder(gray,pad,pad,pad,pad,cv2.BORDER_CONSTANT,value=255) if pad else gray
            for b in zxingcpp.read_barcodes(g):
                if not b.text.strip(): continue
                center=None
                try:
                    pts=[b.position.top_left,b.position.top_right,b.position.bottom_left,b.position.bottom_right]
                    center=((sum(p.x for p in pts)/4-pad+rect[0])/native.width,(sum(p.y for p in pts)/4-pad+rect[1])/native.height)
                except (AttributeError,TypeError): pass
                c={'value':b.text.strip(),'format':str(b.format),'native':native,'center':center}
                if not any(x['value']==c['value'] and x['native'] is native and x['center']==center for x in codes): codes.append(c)
                found.append(c)
        cache[key]=found; return found
    locations={}
    for field,value in values.items():
        if not value: continue
        h=hints.get(field,{}); idx=h.get('image_index',0); locs={}
        if isinstance(idx,int) and 0<=idx<len(frames):
            im,mapping=frames[idx]
            for kind in ('text','barcode'):
                box=h.get(kind+'_bbox'); loc=resolve(box,im,mapping); locs[kind]=loc
                if loc: ImageDraw.Draw(overlays[idx]).rectangle(tuple(float(v)*d/1000 for v,d in zip(box,[im.width,im.height]*2)),outline='green' if kind=='barcode' else 'blue',width=max(2,im.width//300))
        locations[field]=locs
    # Decode once per region, then cross-check all fields against the shared cache.
    if barcode:
        for field,locs in locations.items():
            if field!='serial_number' and not field.startswith('MAC'): continue
            for stage,native,rect in areas_for(locs.get('barcode'),locs.get('text')):
                try:
                    progress(f'Verify {field}: barcode/QR / {stage}'); decode(native,rect)
                    status,_,_=rank_codes(values[field],field,codes,locs.get('text'),locs.get('barcode'))
                    if status=='match': break
                except Exception as exc: warnings.append(f'{field} code: {exc}'); break
    # Reserve exact values for their existing fields before suggesting fuzzy corrections.
    reserved={canonical(v,k) for k,v in values.items() if (k=='serial_number' or k.startswith('MAC')) and any(canonical(c['value'],k)==canonical(v,k) for c in codes)}
    claimed=set()
    for field,value in values.items():
        if not value: continue
        locs=locations.get(field,{}); evidence={'field':field,'ai':value,'checks':[]}
        if barcode and (field=='serial_number' or field.startswith('MAC')):
            status,candidate,pool=rank_codes(value,field,codes,locs.get('text'),locs.get('barcode'),(reserved|claimed)-{canonical(value,field)})
            if status=='suggestion': claimed.add(canonical(candidate,field))
            evidence['checks'].append({'engine':'barcode / QR','status':status,'candidate':transform(candidate,field,'output') if candidate else '','candidates':list(dict.fromkeys(c['value']+' ['+c['format']+']' for c in pool))[:30],'stage':'shared cache; value match only' if not locs.get('text') else 'shared cache; spatial ranking'})
        if ocr:
            candidates=[]; status='unverified'; suggestion=''; stage='none'
            for stage,native,rect in areas_for(locs.get('text'),locs.get('barcode')):
                try:
                    key=(id(native),rect,stage); progress(f'Verify {field}: text / {stage}')
                    if key not in textcache:
                        gray=cv2.cvtColor(np.asarray(native.crop(rect)),cv2.COLOR_RGB2GRAY); lines=[]
                        if tess:
                            for g in [gray,cv2.resize(gray,None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC) if max(gray.shape)<1600 else gray]: lines.append(pytesseract.image_to_string(g,config='--psm 7' if stage=='ROI' else '--psm 11',timeout=10))
                        if paddle: lines.append(paddle_text(gray))
                        textcache[key]=lines; alltext.extend(lines)
                    for line in '\n'.join(textcache[key]).splitlines():
                        line=line.strip()
                        if field=='serial_number': candidates.extend(re.findall(r'[A-Z0-9-]{4,}',line,re.I))
                        elif field.startswith('MAC'): candidates.extend(re.findall(r'(?:[A-F0-9]{12}|(?:[A-F0-9]{2}[:-]){5}[A-F0-9]{2})',line,re.I))
                        else: candidates.append(line)
                    candidates=list(dict.fromkeys(x for x in candidates if x)); status,suggestion=compare(value,candidates,field)
                    if status=='match': break
                except Exception as exc: warnings.append(f'{field} text: {exc}'); break
            evidence['checks'].append({'engine':'text','status':status,'candidate':transform(suggestion,field,'output') if suggestion else '','candidates':candidates[:30],'stage':stage})
        records.append(evidence)
    # Overlay actual decoded code centers on the contact sheet.
    for idx,(im,mapping) in enumerate(frames):
        draw=ImageDraw.Draw(overlays[idx])
        for a,b,A,B,native in mapping:
            for c in codes:
                if c['native'] is native and c['center']:
                    x,y=c['center']; x=a+x*(A-a); y=b+y*(B-b); r=max(4,im.width//150)
                    draw.ellipse((x-r,y-r,x+r,y+r),outline='orange',width=3)
    encoded=[]
    for im in overlays:
        im.thumbnail((1400,1400)); b=io.BytesIO(); im.save(b,'JPEG',quality=85); encoded.append(base64.b64encode(b.getvalue()).decode())
    return records,list(dict.fromkeys(c['value'] for c in codes)),alltext,encoded,warnings
