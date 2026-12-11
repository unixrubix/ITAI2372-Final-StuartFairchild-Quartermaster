import sqlite3, os, json, uuid
from flask import request, session, jsonify, redirect, render_template

def install_manager(app, DB, fields):
    keyfile=os.path.join(os.path.dirname(DB),'session.key')
    try:
        with open(keyfile,'x') as f: f.write(uuid.uuid4().hex+uuid.uuid4().hex)
    except FileExistsError: pass
    with open(keyfile) as f: app.secret_key=os.environ.get('SECRET_KEY') or f.read().strip()
    def connect():
        db=sqlite3.connect(DB,timeout=30); db.row_factory=sqlite3.Row; return db
    with connect() as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,labels TEXT DEFAULT "[]",template TEXT DEFAULT "edge")')
        db.execute("INSERT OR IGNORE INTO projects(id,name) VALUES('default','Default project')")
        for table in ['equipment','batch_jobs']:
            if 'project' not in [r[1] for r in db.execute('PRAGMA table_info('+table+')')]: db.execute("ALTER TABLE "+table+" ADD COLUMN project TEXT DEFAULT 'default'")
    def current(): return session.get('project','default')
    def identity(row):
        room,dev,dev2,mfr,mfr2,model=(v.strip() for v in row)
        dev=' '.join(x for x in (dev,dev2) if x)
        if not dev or any('{' in v or '}' in v for v in row): return None
        return room,dev,' '.join(x for x in (mfr,mfr2) if x),model
    def sync(db,key,rows):
        desired={}
        for row in rows:
            v=identity(row)
            if v: desired[(v[0].casefold(),v[1].casefold())]=v
        existing=db.execute('SELECT * FROM equipment WHERE project=?',(key,)).fetchall()
        for old in existing:
            k=((old['room'] or '').strip().casefold(),(old['device_id'] or '').strip().casefold())
            evidence=bool(old['serial_number'] or old['mac_addresses'] or old['ip_address'] or db.execute('SELECT 1 FROM equipment_images WHERE equipment_id=?',(old['id'],)).fetchone())
            malformed=any(c in (old['device_id'] or '') or c in (old['room'] or '') for c in '{}')
            if k not in desired and not evidence and (old['label_managed'] or malformed):
                db.execute('DELETE FROM equipment WHERE id=?',(old['id'],))
        for room,dev,mfr,model in desired.values():
            old=db.execute('SELECT * FROM equipment WHERE project=? AND lower(trim(room))=lower(?) AND lower(trim(device_id))=lower(?)',(key,room,dev)).fetchall()
            if not old:
                db.execute('INSERT INTO equipment(project,room,device_id,manufacturer,model,serial_number,mac_addresses,label_managed) VALUES(?,?,?,?,?,?,?,1)',(key,room,dev,mfr,model,'',''))
            elif len(old)==1:
                db.execute("UPDATE equipment SET manufacturer=CASE WHEN label_managed=1 OR coalesce(manufacturer,'')='' THEN ? ELSE manufacturer END,model=CASE WHEN label_managed=1 OR coalesce(model,'')='' THEN ? ELSE model END WHERE id=?",(mfr,model,old[0]['id']))
    # Adopt existing exact label matches without deleting unrelated legacy equipment.
    with connect() as db:
        if 'label_managed' not in [r[1] for r in db.execute('PRAGMA table_info(equipment)')]:
            db.execute('ALTER TABLE equipment ADD COLUMN label_managed INTEGER DEFAULT 0')
            for project in db.execute('SELECT id,labels FROM projects').fetchall():
                rows=json.loads(project['labels'])
                for row in rows:
                    v=identity(row)
                    if v: db.execute('UPDATE equipment SET label_managed=1 WHERE project=? AND lower(trim(room))=lower(?) AND lower(trim(device_id))=lower(?)',(project['id'],v[0],v[1]))
                sync(db,project['id'],rows)
    @app.context_processor
    def context():
        with connect() as db: return dict(manager_projects=[dict(r) for r in db.execute('SELECT id,name FROM projects ORDER BY name')],manager_project=current())
    @app.get('/projects/manage')
    def manage(): return render_template('projects.html')
    @app.post('/project/select')
    def select():
        key=request.form.get('project')
        with connect() as db:
            if key=='new':
                name=request.form.get('name','').strip()
                if not name: return redirect('/')
                key=uuid.uuid4().hex; db.execute('INSERT INTO projects(id,name) VALUES(?,?)',(key,name))
            if db.execute('SELECT 1 FROM projects WHERE id=?',(key,)).fetchone(): session['project']=key
        return redirect('/')
    @app.get('/equipment/<int:record_id>')
    def equipment(record_id):
        with connect() as db: r=db.execute('SELECT * FROM equipment WHERE id=? AND project=?',(record_id,current())).fetchone()
        return jsonify(dict(r)) if r else (jsonify(error='Not found'),404)
    @app.get('/dashboard')
    def dashboard():
        with connect() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM catalog_inventory WHERE project=?',(current(),))]
            name=db.execute('SELECT name FROM projects WHERE id=?',(current(),)).fetchone()
        rooms={}
        for r in rows:
            v=rooms.setdefault(r['room'] or 'Unassigned',[0,0]); v[0]+=1; v[1]+=int(all(r.get(f) or (f=='mac_addresses' and r.get('mac_expected')=='no') or (f=='serial_number' and r.get('serial_expected')=='no') for f in fields) and (r.get('ip_expected')!='required' or bool(r.get('ip_address'))))
        return render_template('dashboard.html',rooms=rooms,name=name[0] if name else 'Project')
    @app.errorhandler(ValueError)
    def invalid(e): return jsonify(error=str(e)),400
    @app.get('/labels')
    def editor(): return render_template('label_editor.html')
    @app.get('/api/projects')
    def projects():
        with connect() as db: return jsonify([dict(r) for r in db.execute('SELECT id,name FROM projects ORDER BY name')])
    @app.get('/api/projects/<key>')
    def project(key):
        with connect() as db: r=db.execute('SELECT * FROM projects WHERE id=?',(key,)).fetchone()
        if not r:return jsonify(error='Project not found'),404
        d=dict(r);d['labels']=json.loads(d['labels']);return jsonify(d)
    @app.post('/api/projects')
    def save_project():
        from label_app import validate,validate_template
        d=request.json; key=d.get('id') or uuid.uuid4().hex; name=d.get('name','').strip(); rows=validate(d.get('labels')); template=validate_template(d.get('template','edge'))
        if not name:return jsonify(error='Name required'),400
        with connect() as db:
            db.execute('INSERT INTO projects(id,name,labels,template) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,labels=excluded.labels,template=excluded.template',(key,name,json.dumps(rows),template));sync(db,key,rows)
        session['project']=key
        return jsonify(id=key,name=name,labels=rows,template=template)
    @app.post('/api/projects/<key>/labels')
    def autosave_labels(key):
        from label_app import validate,validate_template
        d=request.json; rows=validate(d.get('labels')); template=validate_template(d.get('template','edge'))
        with connect() as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?',(key,)).fetchone(): return jsonify(error='Project not found'),404
            db.execute('UPDATE projects SET labels=?,template=? WHERE id=?',(json.dumps(rows),template,key));sync(db,key,rows)
        return jsonify(ok=True)
    @app.post('/api/projects/<key>/rename')
    def rename_project(key):
        name=request.json.get('name','').strip()
        if not name or len(name)>150:return jsonify(error='Enter a project name (1–150 characters)'),400
        with connect() as db:
            if not db.execute('UPDATE projects SET name=? WHERE id=?',(name,key)).rowcount:return jsonify(error='Project not found'),404
        return jsonify(ok=True)
    @app.post('/api/projects/delete')
    def delete_projects():
        ids=request.json.get('ids',[])
        if not isinstance(ids,list) or any(not isinstance(k,str) for k in ids): return jsonify(error='Invalid projects'),400
        with connect() as db:
            for k in ids:
                if k=='default' or db.execute('SELECT 1 FROM equipment WHERE project=?',(k,)).fetchone() or db.execute('SELECT 1 FROM batch_jobs WHERE project=?',(k,)).fetchone(): return jsonify(error='Only empty non-default projects can be deleted in v0.1'),409
            db.executemany('DELETE FROM projects WHERE id=?',[(k,) for k in ids])
        if current() in ids: session['project']='default'
        return jsonify(deleted=ids,failed=[])
    from label_app import font,import_csv,export
    app.add_url_rule('/font/serif','label_font',font)
    app.add_url_rule('/api/import','label_import',import_csv,methods=['POST'])
    app.add_url_rule('/api/export','label_export',export,methods=['POST'])
