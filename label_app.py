import csv, io, json, os, re, tempfile, uuid
from pathlib import Path
from flask import Flask, request, jsonify, render_template, send_file
from label_generator import FIELDS, generate, validate_template
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=8*1024*1024
ROOT=Path(os.environ.get('PROJECT_DIR','/projects')); ROOT.mkdir(parents=True,exist_ok=True)

def validate(rows):
    if not isinstance(rows,list) or len(rows)>10000: raise ValueError('Expected up to 10000 labels')
    for row in rows:
        if not isinstance(row,list) or len(row)!=6 or any(not isinstance(v,str) or len(v)>500 or '\n' in v or '\r' in v for v in row): raise ValueError('Each label must have six single-line text fields')
    return rows

def path(key):
    if not re.fullmatch('[a-f0-9]{32}',key): raise ValueError('Invalid project ID')
    return ROOT/(key+'.json')
@app.errorhandler(ValueError)
def bad(e): return jsonify(error=str(e)),400
@app.get("/font/serif")
def font(): return send_file("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",mimetype="font/ttf")
@app.get('/')
def index(): return render_template('index.html')
@app.get('/api/projects')
def projects():
    return jsonify(sorted([{'id':p.stem,'name':json.loads(p.read_text())['name']} for p in ROOT.glob('*.json') if re.fullmatch('[a-f0-9]{32}',p.stem)],key=lambda p:p['name'].lower()))
@app.get('/api/projects/<key>')
def load(key):
    p=path(key)
    if not p.exists(): return jsonify(error='Project not found'),404
    data=json.loads(p.read_text()); data.setdefault('template','edge'); return jsonify(data)
@app.post('/api/projects')
def save():
    d=request.get_json(); key=d.get('id') or uuid.uuid4().hex; name=d.get('name','').strip()
    if not name or len(name)>150: raise ValueError('Enter a project name (1–150 characters)')
    data={'id':key,'name':name,'labels':validate(d.get('labels')),'template':validate_template(d.get('template','edge'))}; p=path(key)
    with tempfile.NamedTemporaryFile(mode='w',dir=ROOT,delete=False,encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False); tmp=f.name
    os.replace(tmp,p); return jsonify(data)
@app.post('/api/projects/delete')
def delete_projects():
    d=request.get_json()
    ids=d.get('ids') if isinstance(d,dict) else None
    if not isinstance(ids,list) or not ids or any(not isinstance(k,str) for k in ids):
        raise ValueError('Select at least one valid project')
    targets=[(k,path(k)) for k in dict.fromkeys(ids)]
    deleted=[]; failed=[]
    for k,p in targets:
        try:
            p.unlink(missing_ok=True); deleted.append(k)
        except OSError:
            failed.append(k)
    return jsonify(deleted=deleted,failed=failed)
@app.post('/api/import')
def import_csv():
    try:
        reader=csv.DictReader(io.StringIO(request.files['file'].read().decode('utf-8-sig')))
        if not reader.fieldnames or not set(FIELDS)<=set(reader.fieldnames): raise ValueError('CSV must contain the six original column names')
        rows=[]
        for row in reader:
            if None in row or any(row.get(f) is None for f in FIELDS): raise ValueError(f'Invalid CSV row {reader.line_num}')
            vals=[row[f].strip() for f in FIELDS]
            if any(vals): rows.append(vals)
        return jsonify(validate(rows))
    except (UnicodeError,csv.Error) as e: raise ValueError(str(e))
@app.post('/api/export')
def export():
    d=request.get_json(); rows=validate(d.get('labels'))
    with tempfile.TemporaryDirectory() as folder:
        src=Path(folder)/'labels.csv'; dest=Path(folder)/'labels.odt'
        with src.open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f); w.writerow(FIELDS); w.writerows(rows)
        generate(src,dest,validate_template(d.get('template','edge'))); data=io.BytesIO(dest.read_bytes())
    return send_file(data,as_attachment=True,download_name='labels.odt',mimetype='application/vnd.oasis.opendocument.text')
