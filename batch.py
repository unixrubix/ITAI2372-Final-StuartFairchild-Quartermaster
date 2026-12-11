import base64
import scan_evidence as evidence
import io,json,sqlite3,threading,time,os,fcntl
from flask import request,jsonify,render_template,send_file,session
from werkzeug.datastructures import MultiDict
from rules import load

def install(app, DB, DATA, FIELDS, scan, record_values):
    def connect():
        db=sqlite3.connect(DB,timeout=30); db.row_factory=sqlite3.Row; return db
    with connect() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS batch_jobs(id INTEGER PRIMARY KEY, name TEXT, status TEXT, settings TEXT, result TEXT, error TEXT, priority INTEGER DEFAULT 0, revision INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS batch_images(job INTEGER, idx INTEGER, name TEXT, content BLOB, PRIMARY KEY(job,idx)); CREATE TABLE IF NOT EXISTS batch_control(id INTEGER PRIMARY KEY, paused INTEGER); INSERT OR IGNORE INTO batch_control VALUES(1,0);''')
        db.execute('BEGIN IMMEDIATE')
        for col, typ in [('created_at','TEXT'),('scanned_at','TEXT'),('scan_tries','INTEGER NOT NULL DEFAULT 0'),('retry_fields','TEXT')]:
            if col not in [r[1] for r in db.execute('PRAGMA table_info(batch_jobs)')]:
                db.execute('ALTER TABLE batch_jobs ADD COLUMN '+col+' '+typ)
        db.execute("UPDATE batch_jobs SET scan_tries=1 WHERE scan_tries=0 AND status IN ('review','saved','processing')")
    defaults=dict(engine='vision',mode='auto',brightness='150',saturation='65',verify_mode='label',padding='15',tess='1',paddle='0',barcode='1',verify_ocr='1',verify_barcode='1',full_fallback='0',selected='[0]')
    def settings(raw): return {**{k:str(raw.get(k,v)) for k,v in defaults.items()}, "rules":json.dumps(load(DB))}
    def images():
        files=request.files.getlist('images'); return [(f.filename or 'image.jpg',f.read()) for f in files]
    def put_images(db,j,files):
        db.execute('DELETE FROM batch_images WHERE job=?',(j,)); db.executemany('INSERT INTO batch_images VALUES(?,?,?,?)',[(j,i,n,b) for i,(n,b) in enumerate(files)])
    def worker():
        # OS lock elects exactly one worker across Gunicorn processes.
        with open(os.path.join(DATA,'batch.lock'),'a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            with connect() as db: db.execute("UPDATE batch_jobs SET status='waiting' WHERE status='processing'")
            while True:
                try:
                    with connect() as db:
                        db.execute('BEGIN IMMEDIATE'); j=None
                        if not db.execute('SELECT paused FROM batch_control').fetchone()[0]:
                            j=db.execute("SELECT * FROM batch_jobs WHERE status='waiting' ORDER BY priority DESC,id LIMIT 1").fetchone()
                            if j: db.execute("UPDATE batch_jobs SET status='processing',scan_tries=scan_tries+1,revision=revision+1 WHERE id=?",(j['id'],)); files=db.execute('SELECT * FROM batch_images WHERE job=? ORDER BY idx',(j['id'],)).fetchall()
                    if not j: time.sleep(.6); continue
                    try:
                        data=MultiDict(json.loads(j['settings']).items()); data.add('_batch_evidence','1')
                        if j['retry_fields'] is not None: data.add('_retry_fields',j['retry_fields'])
                        for f in files: data.add('images',(io.BytesIO(f['content']),f['name']))
                        with app.test_request_context('/scan',method='POST',data=data):
                            session['project']=j['project']
                            response=app.make_response(scan()); result=response.get_json(); error=result.get('error','') if response.status_code>=400 else ''
                        if not error and 'AI failed:' in str(result.get('notes','')): error=result['notes']
                        if not error and not any(result.get(k) for k in FIELDS): error=result.get('notes') or 'No fields recognized'
                    except Exception as e: result={}; error=str(e); app.logger.exception('Batch scan failed')
                    if j['retry_fields'] is not None:
                        protected=json.loads(j['retry_fields'])
                        result.update(protected)
                        result['verification']=[v for v in result.get('verification',[]) if v.get('field') not in protected and not ('mac_addresses' in protected and str(v.get('field','')).upper().startswith('MAC'))]
                    with connect() as db:
                        db.execute("UPDATE batch_jobs SET status='review',result=?,error=?,scanned_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),retry_fields=NULL,revision=revision+1 WHERE id=? AND status='processing'",(json.dumps(result),error,j['id']))
                except Exception: app.logger.exception('Batch worker error'); time.sleep(2)
    started=False; mutex=threading.Lock()
    @app.before_request
    def start_worker():
        nonlocal started
        with mutex:
            if not started: threading.Thread(target=worker,daemon=True).start(); started=True
    @app.before_request
    def scope_job():
        if request.path.startswith('/batch/job/'):
            try: j=int(request.path.split('/')[3])
            except (ValueError,IndexError): return jsonify(error='Invalid job'),400
            with connect() as db:
                if not db.execute('SELECT 1 FROM batch_jobs WHERE id=? AND project=?',(j,session.get('project','default'))).fetchone(): return jsonify(error='Job not found'),404
    @app.get('/batch')
    def page(): return render_template('batch.html',fields=FIELDS)
    @app.get('/batch/state')
    def state():
        with connect() as db:
            jobs=[]
            for j in db.execute("SELECT * FROM batch_jobs WHERE project=? AND status NOT IN ('saved','cancelled') ORDER BY CASE status WHEN 'processing' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END,CASE WHEN status='review' THEN scanned_at END DESC,priority DESC,CASE WHEN status='review' THEN -id ELSE id END",(session.get("project","default"),)):
                d=dict(j); r=json.loads(d.pop('result') or '{}'); d['result']={k:r.get(k,'') for k in FIELDS}; d['result']['verification']=r.get('verification',[]); d['ai_attempts']=r.get('ai_attempts',0); d['ai_feedback']=r.get('notes','') if 'AI partial recovery:' in r.get('notes','') or 'JSON recovered successfully' in r.get('notes','') else '';  d['retryable']=d['status']=='review'; d.pop('retry_fields',None); jobs.append(d)
            return jsonify(jobs=jobs,paused=bool(db.execute('SELECT paused FROM batch_control').fetchone()[0]),inventory=[dict(r) for r in db.execute('SELECT equipment.*, EXISTS(SELECT 1 FROM equipment_images WHERE equipment_id=equipment.id) AS has_image FROM catalog_inventory AS equipment WHERE project=? ORDER BY id DESC',(session.get('project','default'),))])
    @app.post('/batch/upload')
    def upload():
        files=images(); opts=settings(request.form)
        if not files or any(not b for _,b in files): return jsonify(error='Choose nonempty images'),400
        with connect() as db:
            for n,b in files:
                j=db.execute("INSERT INTO batch_jobs(name,status,settings,project,created_at) VALUES(?,'waiting',?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'))",(n,json.dumps(opts),session.get("project","default"))).lastrowid; put_images(db,j,[(n,b)])
        return jsonify(ok=True)
    @app.get('/live')
    def live_page(): return render_template('live.html')
    @app.post('/live/upload')
    def live_upload():
        files=images(); opts=settings(request.form)
        if not 1 <= len(files) <= 4 or any(not b for _,b in files): return jsonify(error='Choose 1–4 nonempty images'),400
        # Grouped captures retain every photograph rather than only the largest crop.
        if len(files)>1: opts['mode']='full'
        with connect() as db:
            j=db.execute("INSERT INTO batch_jobs(name,status,settings,project,created_at) VALUES(?,'waiting',?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now'))",(files[0][0],json.dumps(opts),session.get("project","default"))).lastrowid
            put_images(db,j,files)
        return jsonify(ok=True,id=j)
    @app.post('/batch/control')
    def control():
        action=request.json.get('action')
        with connect() as db:
            if action=='cancel':
                db.execute("UPDATE batch_jobs SET status='cancelled',result=NULL,revision=revision+1 WHERE status IN ('waiting','processing','review') AND project=?",(session.get('project','default'),)); db.execute("DELETE FROM batch_images WHERE job IN (SELECT id FROM batch_jobs WHERE status='cancelled')"); db.execute('UPDATE batch_control SET paused=1')
            elif action in ('pause','resume'): db.execute('UPDATE batch_control SET paused=?',(int(action=='pause'),))
            else: return jsonify(error='Invalid action'),400
        return jsonify(ok=True)
    @app.get('/batch/job/<int:j>')
    def job(j):
        with connect() as db:
            row=db.execute('SELECT * FROM batch_jobs WHERE id=?',(j,)).fetchone()
            if not row: return jsonify(error='Job not found'),404
            d=dict(row); d['result']=json.loads(d['result'] or '{}'); d['result'].pop('_evidence',None); d['settings']=json.loads(d['settings']); d['images']=[dict(r) for r in db.execute('SELECT idx,name FROM batch_images WHERE job=? ORDER BY idx',(j,))]; return jsonify(d)
    @app.get('/batch/job/<int:j>/image/<int:i>')
    def image(j,i):
        with connect() as db: r=db.execute('SELECT * FROM batch_images WHERE job=? AND idx=?',(j,i)).fetchone()
        if not r: return jsonify(error='Image not found'),404
        return send_file(io.BytesIO(r['content']),download_name=r['name'])
    @app.post('/batch/job/<int:j>/rescan')
    def rescan(j):
        files=images()
        with connect() as db:
            db.execute('BEGIN IMMEDIATE'); row=db.execute('SELECT status,result FROM batch_jobs WHERE id=?',(j,)).fetchone()
            if not row or row['status']!='review': return jsonify(error='Job is no longer in review'),409
            if files: put_images(db,j,files)
            protected=preserved_fields(json.loads(row['result'] or '{}'),json.loads(request.form.get('review_fields','{}')))
            db.execute("UPDATE batch_jobs SET status='waiting',priority=1,settings=?,retry_fields=?,error='',revision=revision+1 WHERE id=?",(json.dumps(settings(request.form)),json.dumps(protected),j))
        return jsonify(ok=True)
    def preserved_fields(previous, edits):
        return {k: str(edits.get(k,previous.get(k,'')) or '').strip() for k in FIELDS if str(edits.get(k,previous.get(k,'')) or '').strip()}
    @app.post('/batch/job/<int:j>/retry', endpoint='batch_job_retry')
    def retry_job(j):
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT result FROM batch_jobs WHERE id=? AND status='review'",(j,)).fetchone()
            if not row: return jsonify(error='Job is no longer in review'),409
            edits=request.get_json(silent=True) or {}
            protected=preserved_fields(json.loads(row['result'] or '{}'),edits)
            cur=db.execute("UPDATE batch_jobs SET status='waiting',priority=1,error='',retry_fields=?,revision=revision+1 WHERE id=? AND status='review' AND EXISTS (SELECT 1 FROM batch_images WHERE job=?)",(json.dumps(protected),j,j))
            if not cur.rowcount: return jsonify(error='Job is no longer in review or images are missing'),409
        return jsonify(ok=True)
    @app.post('/batch/job/<int:j>/save', endpoint='batch_job_save')
    def save(j):
        try: values=record_values(request.json)
        except ValueError as e: return jsonify(error=str(e)),400
        with connect() as db:
            db.execute('BEGIN IMMEDIATE'); cur=db.execute("UPDATE batch_jobs SET status='saved',revision=revision+1 WHERE id=? AND status='review'",(j,))
            if not cur.rowcount: return jsonify(error='Job is no longer in review'),409
            project=db.execute('SELECT project FROM batch_jobs WHERE id=?',(j,)).fetchone()[0]
            matches=db.execute('SELECT * FROM equipment WHERE project=? AND lower(room)=lower(?) AND lower(device_id)=lower(?)',(project,values[0],values[1])).fetchall() if values[0] and values[1] else []
            if len(matches)>1: db.rollback(); return jsonify(error='Ambiguous equipment match; correct room/device identifier'),409
            if matches:
                old=matches[0]
                if any(old[f] and v and str(old[f]).casefold()!=v.casefold() for f,v in zip(FIELDS,values)): db.rollback(); return jsonify(error='Conflicting existing equipment fields; edit inventory explicitly'),409
                db.execute('UPDATE equipment SET '+','.join(f+'=?' for f in FIELDS)+' WHERE id=?',[old[f] or v for f,v in zip(FIELDS,values)]+[old['id']])
                record_id=old['id']
            else: record_id=db.execute('INSERT INTO equipment (room,device_id,manufacturer,model,serial_number,mac_addresses,ip_address,project) VALUES (?,?,?,?,?,?,?,?)',values+[project]).lastrowid
            result=json.loads(db.execute('SELECT result FROM batch_jobs WHERE id=?',(j,)).fetchone()[0] or '{}')
            image=result.pop('_evidence',None)
            if image: evidence.attach(db,record_id,base64.b64decode(image))
            db.execute('UPDATE batch_jobs SET result=? WHERE id=?',(json.dumps(result),j))
            db.execute('DELETE FROM batch_images WHERE job=?',(j,))
        return jsonify(ok=True)

    @app.post('/batch/job/<int:j>/cancel')
    def cancel_job(j):
        with connect() as db:
            cur=db.execute("UPDATE batch_jobs SET status='cancelled',result=NULL,revision=revision+1 WHERE id=? AND project=? AND status IN ('waiting','processing','review')",(j,session.get('project','default')))
            if not cur.rowcount: return jsonify(error='Job is no longer active'),409
            db.execute('DELETE FROM batch_images WHERE job=?',(j,))
        return jsonify(ok=True)

    @app.post('/batch/job/<int:j>/discard', endpoint='batch_job_discard')
    def discard(j):
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            cur=db.execute("UPDATE batch_jobs SET status='cancelled',result=NULL,revision=revision+1 WHERE id=? AND status='review'",(j,))
            if not cur.rowcount: return jsonify(error='Job is no longer in review'),409
            db.execute('DELETE FROM batch_images WHERE job=?',(j,))
        return jsonify(ok=True)
