import os, json, time, threading
from datetime import datetime, timezone
from flask import request, session, jsonify
import requests

EVENTS = {'PageView','ViewContent','AddToCart','InitiateCheckout','AddPaymentInfo','Purchase'}
lock = threading.Lock()

def install(app, data_dir):
    path = os.path.join(data_dir, 'marketing-events.jsonl')
    def record(event):
        try:
            with lock, open(path,'a',encoding='utf-8') as f:
                f.write(json.dumps({'event':event,'time':time.time()})+'\n')
        except OSError:
            app.logger.warning('Marketing log unavailable')
    @app.post('/api/marketing/event')
    def event():
        if not request.is_json or request.headers.get('Sec-Fetch-Site') == 'cross-site':
            return jsonify(ok=False),400
        name=(request.get_json(silent=True) or {}).get('event')
        if name not in EVENTS-{'Purchase'}: return jsonify(ok=False),400
        record(name)
        return jsonify(ok=True)
    def summary():
        counts=dict.fromkeys(sorted(EVENTS),0)
        try:
            with lock, open(path,encoding='utf-8') as f:
                for line in f:
                    try:
                        row=json.loads(line)
                        if row['time'] >= time.time()-7*86400 and row['event'] in counts: counts[row['event']]+=1
                    except (ValueError,KeyError,TypeError): pass
        except OSError: pass
        return counts
    def purchase(pedido):
        record('Purchase')
        if request.form.get('marketing_consent') != 'yes': return
        event_id='nunes-order-'+str(pedido.id)
        session['marketing_purchase']={'id':pedido.id,'event_id':event_id}
        token=os.getenv('META_ACCESS_TOKEN'); version=os.getenv('META_GRAPH_VERSION')
        if not token or not version: return
        user={}
        for k in ('_fbp','_fbc'):
            if request.cookies.get(k): user[k[1:]]=request.cookies[k]
        if request.remote_addr: user['client_ip_address']=request.remote_addr
        if request.user_agent.string: user['client_user_agent']=request.user_agent.string
        payload={'data':[{'event_name':'Purchase','event_time':int(time.time()),'event_id':event_id,'action_source':'website','event_source_url':request.url_root.rstrip('/')+'/checkout','user_data':user,'custom_data':{'currency':'BRL','value':float(pedido.total)}}]}
        def send():
            try:
                r=requests.post('https://graph.facebook.com/'+version+'/3071249169908395/events',headers={'Authorization':'Bearer '+token},json=payload,timeout=8)
                if not r.ok: app.logger.warning('Meta CAPI HTTP %s',r.status_code)
            except requests.RequestException: app.logger.warning('Meta CAPI unavailable')
        threading.Thread(target=send,daemon=True).start()
    return purchase, summary
