"""Ordered, configurable regex transformations; context-local per scan."""
import re,json,sqlite3
from contextvars import ContextVar
DEFAULT=[dict(name='MAC separators',field='MAC',stage='compare',pattern=r'[:.\-\s]',replacement='',enabled=True),dict(name='Serial prefix',field='serial_number',stage='both',pattern=r'(?i)^(?:SERIAL(?: NUMBER)?|S/N|SN)\s*[:#-]?\s*(?=[A-Z0-9])',replacement='',enabled=True),dict(name='MAC colon format',field='MAC',stage='output',pattern=r'(?i)^([0-9a-f]{2})[:.\-\s]*([0-9a-f]{2})[:.\-\s]*([0-9a-f]{2})[:.\-\s]*([0-9a-f]{2})[:.\-\s]*([0-9a-f]{2})[:.\-\s]*([0-9a-f]{2})$',replacement=r'\1:\2:\3:\4:\5:\6',enabled=True)]
active=ContextVar('rules',default=DEFAULT)
def validate(rows):
    if not isinstance(rows,list) or len(rows)>50: raise ValueError('Expected up to 50 rules')
    for r in rows:
        if not isinstance(r,dict) or r.get('field') not in ('MAC','serial_number','room','device_id','manufacturer','model') or r.get('stage') not in ('compare','output','both'): raise ValueError('Invalid rule field or stage')
        for k in ('name','pattern','replacement'):
            if not isinstance(r.get(k),str) or len(r[k])>500: raise ValueError('Invalid rule text')
        re.compile(r['pattern']).sub(r['replacement'],'test')
    return rows

def load(db):
    with sqlite3.connect(db) as c:
        c.execute('CREATE TABLE IF NOT EXISTS recognition_rules (id INTEGER PRIMARY KEY, data TEXT)')
        row=c.execute('SELECT data FROM recognition_rules WHERE id=1').fetchone()
    return json.loads(row[0]) if row else DEFAULT

def store(db,rows):
    validate(rows)
    with sqlite3.connect(db) as c: c.execute('INSERT OR REPLACE INTO recognition_rules VALUES(1,?)',(json.dumps(rows),))

def transform(value,field,stage):
    s=str(value).strip(); field='MAC' if field.startswith('MAC') else field
    for r in active.get():
        if r.get('enabled',True) and r['field']==field and r['stage'] in (stage,'both'): s=re.sub(r['pattern'],r['replacement'],s)
    return s.upper() if field=='MAC' or stage=='compare' else s
