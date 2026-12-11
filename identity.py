import re

def norm(v):
    return ' '.join(str(v or '').casefold().split())

def reconcile(result, rows, warnings):
    room, dev, serial = (norm(result.get(k)) for k in ('room','device_id','serial_number'))
    rooms={norm(r['room']):r['room'] for r in rows if r['room']}
    combined=norm(str(result.get('room',''))+' - '+str(result.get('device_id','')))
    if combined in rooms and room != combined:
        result['room']=rooms[combined]; result['device_id']=''; room=combined; dev=''
        warnings.append('Restored complete preloaded room name; verify device ID.')
    elif room in rooms: result['room']=rooms[room]
    candidates=[r for r in rows if norm(r['room'])==room and room]
    exact=[r for r in candidates if norm(r['device_id'])==dev and dev]
    swapped=[r for r in candidates if norm(r['device_id'])==serial and serial]
    match=exact if exact else swapped
    if len(match)==1:
        r=match[0]; result['room']=r['room']; result['device_id']=r['device_id']
        if serial==norm(r['device_id']):
            result['serial_number']=''; warnings.append('Device ID was recognized as serial number; serial cleared for verification.')
    elif serial and any(norm(r['device_id'])==serial for r in candidates):
        result['serial_number']=''; warnings.append('Serial matches a preloaded device ID; verify manually.')
    return result
