"""Bounded Ollama retries; never synthesize missing recognition values."""
import json, os, re, time, uuid, math
from pathlib import Path
import requests

def enabled(name, default=True):
    return os.getenv(name, str(default)).lower() in ('1','true','yes','on')

def clean(text):
    text=text.strip().lstrip('\ufeff').strip()
    m=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',text,re.S|re.I)
    if m: text=m.group(1)
    # Remove trailing commas only outside quoted strings.
    return re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])',lambda m: '' if m.group() == ',' else m.group(),text)

def prefix(text):
    """Recover only complete top-level key/value pairs before first syntax error."""
    decoder=json.JSONDecoder(); text=text.lstrip(); out={}
    if not text.startswith('{'): return out
    pos=1
    while True:
        try:
            pos += len(text[pos:])-len(text[pos:].lstrip())
            key,pos=decoder.raw_decode(text,pos)
            if not isinstance(key,str) or key in out: break
            pos += len(text[pos:])-len(text[pos:].lstrip())
            if text[pos:pos+1]!=':': break
            pos+=1; pos+=len(text[pos:])-len(text[pos:].lstrip())
            value,end=decoder.raw_decode(text,pos)
            tail=text[end:].lstrip()
            if not tail or tail[0] not in ',}': break
            out[key]=value
            if tail[0]=='}': break
            pos=len(text)-len(tail)+1
        except (ValueError,IndexError): break
    return out

def validate(obj,schema):
    if not isinstance(obj,dict): raise ValueError('Expected JSON object')
    out={}
    for k,spec in schema['properties'].items():
        v=obj.get(k)
        if spec.get('type')=='string' and isinstance(v,str): out[k]=v
        elif k=='mac_addresses' and isinstance(v,list):
            out[k]=[m for m in v if isinstance(m,dict) and isinstance(m.get('label'),str) and isinstance(m.get('value'),str)]
        elif k=='regions' and isinstance(v,list):
            def box(b): return b is None or (isinstance(b,list) and len(b)==4 and all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1000 for x in b) and b[0]<b[2] and b[1]<b[3])
            out[k]=[h for h in v if isinstance(h,dict) and isinstance(h.get('field'),str) and type(h.get('image_index')) is int and h['image_index']>=0 and all(key in h and box(h[key]) for key in ('text_bbox','barcode_bbox'))]
    return out

def chat(url, body, timeout, schema, log, data_dir, post=requests.post, scan=False):
    recovery=enabled('OLLAMA_JSON_RECOVERY'); retries=max(0,min(2,int(os.getenv('OLLAMA_JSON_MAX_RETRIES','2')))) if recovery else 0
    body={**body,'options':dict(body.get('options',{}))}; start=time.monotonic(); best={}; last=''; attempts=0
    original_schema=schema; collected={}
    if scan: body['options']['repeat_penalty']=1.1
    for i in range(retries+1):
        remaining=timeout-(time.monotonic()-start)
        if remaining<=1: break
        attempts+=1
        if scan:
            body['stream']=True
            body['options']['temperature']=[0,0.15,0.3][i]
        r=post(url,json=body,timeout=(min(10,remaining),remaining),**({'stream':True} if scan else {}))
        if not r.ok:
            if recovery and r.status_code==400 and 'context' in r.text.lower() and i<retries:
                ctx=body['options'].get('num_ctx',8192); cap=max(ctx,int(os.getenv('OLLAMA_MAX_NUM_CTX','32768')))
                if ctx<cap: body['options']['num_ctx']=min(cap,ctx*2); log('AI context retry'); continue
            raise ValueError(f'Ollama HTTP {r.status_code}: {r.text[:1000]}')
        p=stream_result(r,start+timeout) if scan else r.json(); raw=p.get('message',{}).get('content',''); reason=p.get('done_reason'); log(f'AI attempt {attempts}: reason={reason}, input={p.get("prompt_eval_count")}, output={p.get("eval_count")}, seconds={p.get("total_duration",0)/1e9:.2f}')
        try:
            text=clean(raw) if recovery else raw
            obj=json.loads(text); valid=validate(obj,schema)
            if reason in ('length','repetition','deadline'): raise ValueError('Output '+reason)
            if any(k not in valid for k in schema.get('required',[])): raise ValueError('Missing or invalid required fields')
            return {**collected,**valid},attempts,('JSON recovered successfully' if i or text!=raw.strip() else '')
        except (ValueError,TypeError) as exc:
            last=str(exc); log('AI JSON error: '+last)
            if enabled('OLLAMA_JSON_DEBUG_LOG',False):
                try:
                    folder=Path(data_dir)/'ai_debug'; folder.mkdir(mode=0o700,exist_ok=True); path=folder/(uuid.uuid4().hex+'.json'); fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'w') as f: json.dump({'error':last,'done_reason':reason,'content':raw},f)
                    for old in sorted(folder.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[100:]: old.unlink(missing_ok=True)
                except OSError as e: log('AI debug storage failed: '+str(e))
            if recovery and isinstance(raw,str):
                try: candidate=validate(json.loads(clean(raw)),schema)
                except ValueError: candidate=validate(prefix(clean(raw)),schema)
                candidate={k:v for k,v in candidate.items() if k not in ('regions','notes') and (v or scan)}
                if len(candidate)>len(best): best=candidate
                if scan:
                    for k,v in candidate.items(): collected.setdefault(k,v)
                    missing=[k for k in original_schema.get('required',[]) if k not in collected]
                    if collected and not missing: return collected,attempts,'AI partial recovery: verify recovered fields; '+last
                    if collected and missing:
                        schema={**original_schema,'properties':{k:v for k,v in original_schema['properties'].items() if k in missing or k=='regions'},'required':missing}
                        body['format']=schema
                        body['messages']=[{**m,'content':m['content']+'\nRetry: return ONLY these unresolved fields: '+', '.join(missing)+'. No explanations.'} if m.get('role')=='user' else m for m in body['messages']]
                    best=collected.copy()
            if reason=='length':
                n=body['options'].get('num_predict',2048); body['options']['num_predict']=min(max(n,int(os.getenv('OLLAMA_MAX_NUM_PREDICT','8192'))),n*2)
    if recovery and best and enabled('OLLAMA_JSON_PARTIAL_RECOVERY'): return best,attempts,'AI partial recovery: verify recovered fields; '+last
    exc=ValueError(f'JSON recovery failed after {attempts} AI attempts: {last}'); exc.ai_attempts=attempts; raise exc


def repeated(text):
    # Detect a contiguous repeated suffix, not repeated identifiers elsewhere.
    tail=text[-2048:]
    for n in range(8,min(256,len(tail)//5)+1):
        unit=tail[-n:]
        if tail.endswith(unit*5) and n*5>=80: return True
    return bool(re.search(r'(.)\1{79,}$',tail,re.S))

def stream_result(response, deadline):
    parts=[]; final={}; reason=None; size=0
    try:
        for line in response.iter_lines():
            if time.monotonic()>deadline: reason='deadline'; break
            if not line: continue
            p=json.loads(line)
            if p.get('error'): raise ValueError(str(p['error']))
            chunk=p.get('message',{}).get('content',''); parts.append(chunk); size+=len(chunk)
            if size>=256 and repeated(''.join(parts)[-2048:]): reason='repetition'; break
            if p.get('done'): final=p; break
        return {**final,'message':{'content':''.join(parts)},'done_reason':reason or final.get('done_reason')}
    finally: response.close()
