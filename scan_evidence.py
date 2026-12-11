"""Latest accepted scan evidence; no inferred spatial attribution."""
import io, json, textwrap, uuid
from PIL import Image, ImageDraw, ImageFont
from verification import resolve

def init(db):
    db.executescript('''CREATE TABLE IF NOT EXISTS equipment_images(equipment_id INTEGER PRIMARY KEY, image BLOB NOT NULL, captured_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS pending_images(token TEXT PRIMARY KEY, project TEXT NOT NULL, image BLOB NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TRIGGER IF NOT EXISTS equipment_image_delete AFTER DELETE ON equipment BEGIN DELETE FROM equipment_images WHERE equipment_id=OLD.id; END;''')

def annotate(originals,crops,frames,ai,result,fields):
    im=originals[-1].copy(); im.thumbnail((2400,2400)); draw=ImageDraw.Draw(im)
    font=ImageFont.load_default(size=max(18,im.width//65))
    values={k:ai.get(k,'') for k in fields[:-1]}; values.update({m.get('label',''):m.get('value','') for m in ai.get('mac_addresses',[]) if isinstance(m,dict)})
    lines=[]; located=set(); boxes={}
    for h in (ai.get('regions') or []):
        if not isinstance(h,dict): continue
        f=h.get('field'); idx=h.get('image_index'); value=values.get(f)
        if not value or not isinstance(idx,int) or not 0<=idx<len(frames): continue
        frame,mapping=frames[idx]; loc=resolve(h.get('text_bbox'),frame,mapping) or resolve(h.get('barcode_bbox'),frame,mapping)
        if not loc: continue
        native,b=loc
        if native is originals[-1]: rect=tuple(int(v*d) for v,d in zip(b,[im.width,im.height]*2))
        elif native.info.get('source_index')==len(originals)-1 and native.info.get('source_box'):
            x,y,X,Y=native.info['source_box']; rect=tuple(int(v*d) for v,d in zip((x/originals[-1].width,y/originals[-1].height,X/originals[-1].width,Y/originals[-1].height),[im.width,im.height]*2))
        else: continue
        if rect not in boxes: boxes[rect]=len(boxes)+1
        n=boxes[rect]; located.add(f); lines.append(f'[{n}] {f}: {value}')
    for rect,n in boxes.items():
        draw.rectangle(rect,outline='#00ff70',width=max(3,im.width//400)); x,y=rect[:2]; draw.rectangle((x,y,x+55,y+32),fill='black'); draw.text((x+3,y+2),str(n),font=font,fill='white')
    lines=['Latest uploaded scan — AI locations are approximate']+lines+['Unlocated / other photos / reconciled scan values:']+[f'{k}: {result.get(k)}' for k in fields if result.get(k) and (k not in located or result.get(k)!=values.get(k))]
    width=max(im.width,700); wrapped=[]
    for line in lines: wrapped.extend(textwrap.wrap(str(line),width=max(25,int(width/(max(18,im.width//65)*.65)))) or [''])
    step=max(28,im.width//65+10); out=Image.new('RGB',(width,im.height+step*(len(wrapped)+1)), 'white'); out.paste(im,(0,0)); d=ImageDraw.Draw(out)
    for i,line in enumerate(wrapped): d.text((8,im.height+8+i*step),line,font=font,fill='black')
    buf=io.BytesIO(); out.save(buf,'JPEG',quality=90); return buf.getvalue()

def attach(db,record_id,image):
    if image: db.execute('INSERT INTO equipment_images VALUES(?,?,CURRENT_TIMESTAMP) ON CONFLICT(equipment_id) DO UPDATE SET image=excluded.image,captured_at=excluded.captured_at',(record_id,image))

def consume(db,record_id,project,token):
    if not token: return
    row=db.execute('SELECT image FROM pending_images WHERE token=? AND project=?',(token,project)).fetchone()
    if not row: raise ValueError('Scan evidence expired; scan again before saving')
    attach(db,record_id,row[0]); db.execute('DELETE FROM pending_images WHERE token=?',(token,))
