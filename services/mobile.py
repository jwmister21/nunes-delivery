import os,json,secrets,threading
from flask import request,session,jsonify,abort,render_template_string
from concurrent.futures import ThreadPoolExecutor
pool=ThreadPoolExecutor(max_workers=3)
lock=threading.Lock()
def enviar(app, tipo, token, titulo, corpo):
    def trabalho():
        try:
            import firebase_admin
            from firebase_admin import credentials,messaging
            with lock:
                try: fb=firebase_admin.get_app(tipo)
                except ValueError: fb=firebase_admin.initialize_app(credentials.Certificate(json.loads(os.environ['FIREBASE_'+tipo+'_JSON'])),name=tipo)
            messaging.send(messaging.Message(token=token,notification=messaging.Notification(title=titulo,body=corpo),android=messaging.AndroidConfig(priority='high',notification=messaging.AndroidNotification(channel_id='nunes_alertas',sound='default'))),app=fb)
        except Exception as exc: app.logger.warning('Firebase %s: %s',tipo,type(exc).__name__)
    pool.submit(trabalho)
def instalar_cliente(app,db):
    class Dispositivo(db.Model):
        __tablename__='mobile_dispositivos'
        id=db.Column(db.String(80),primary_key=True)
        token=db.Column(db.Text)
    class Vinculo(db.Model):
        __tablename__='mobile_pedidos'
        pedido_id=db.Column(db.Integer,primary_key=True)
        dispositivo=db.Column(db.String(80),nullable=False)
    @app.post('/mobile/cliente/token')
    def mobile_token():
        if not request.is_json or request.headers.get('X-Nunes')!='1': abort(403)
        token=str((request.get_json(silent=True) or {}).get('token',''))
        if not token or len(token)>4096: abort(400)
        ident=session.get('mobile_cliente') or secrets.token_urlsafe(32); session['mobile_cliente']=ident
        d=db.session.get(Dispositivo,ident)
        if not d: d=Dispositivo(id=ident); db.session.add(d)
        d.token=token; db.session.commit(); return jsonify(ok=True)
    @app.get('/aplicativos')
    def aplicativos():
        return render_template_string('''<!doctype html><meta name="viewport" content="width=device-width"><body style="background:#111;color:white;font:18px system-ui;padding:24px"><h1 style="color:#ff851b">Nunes Delivery</h1><p>Aplicativos Android</p>{% for nome,url in links %}<p>{% if url %}<a style="color:#ff851b" href="{{url}}">Baixar {{nome}}</a>{% else %}{{nome}} — em preparação{% endif %}</p>{% endfor %}<a style="color:white" href="/">Voltar ao cardápio</a></body>''',links=[('Cliente',os.getenv('APK_CLIENTE_URL')),('Motoboy',os.getenv('APK_MOTOBOY_URL'))])
    def registrar(p):
        try:
            ident=session.get('mobile_cliente')
            if ident and db.session.get(Dispositivo,ident):
                db.session.add(Vinculo(pedido_id=p.id,dispositivo=ident)); db.session.commit(); avisar(p)
        except Exception: db.session.rollback(); app.logger.exception('Vínculo mobile')
    def avisar(p):
        try:
            v=db.session.get(Vinculo,p.id); d=db.session.get(Dispositivo,v.dispositivo) if v else None
            if d and d.token: enviar(app,'CLIENTE',d.token,'Nunes Delivery',f'Pedido #{p.id}: {p.status}')
        except Exception: app.logger.exception('Aviso mobile')
    return registrar,avisar
