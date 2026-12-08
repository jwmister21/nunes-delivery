import os, json, hmac
from datetime import datetime, timedelta
from flask import Blueprint, request, session, jsonify, render_template, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import text

def instalar(app, db, Pedido, avisar_cliente):
    bp = Blueprint('motoboy', __name__, url_prefix='/motoboy')
    class Motorista(db.Model):
        __tablename__='moto_motoristas'
        id=db.Column(db.Integer, primary_key=True)
        nome=db.Column(db.String(100), nullable=False)
        login=db.Column(db.String(80), unique=True, nullable=False)
        senha=db.Column(db.String(255), nullable=False)
        online=db.Column(db.Boolean, default=False)
        push=db.Column(db.Text)
        latitude=db.Column(db.Float)
        longitude=db.Column(db.Float)
    class Entrega(db.Model):
        __tablename__='moto_entregas'
        pedido_id=db.Column(db.Integer, primary_key=True)
        motorista_id=db.Column(db.Integer, nullable=False)
        ganho=db.Column(db.Float, default=0)
        concluida=db.Column(db.DateTime)
    def motorista():
        m=db.session.get(Motorista, session.get('moto_id')) if session.get('moto_id') else None
        if not m: abort(401)
        return m
    def dados(): return request.get_json(silent=True) or {}
    @bp.before_request
    def proteger():
        if request.method=='POST' and (request.headers.get('X-Moto')!='1' or not request.is_json): abort(403)
    @bp.get('/')
    def inicio(): return render_template('motoboy.html', public_key=os.getenv('MOTO_VAPID_PUBLIC',''))
    @bp.get('/sw.js')
    def sw(): return send_from_directory(app.static_folder+'/motoboy','sw.js', mimetype='application/javascript')
    @bp.post('/cadastro')
    def cadastro():
        d=dados(); chave=os.getenv('MOTO_ADMIN_KEY','')
        if len(chave)<20 or not hmac.compare_digest(str(d.get('chave','')),chave): abort(403)
        login=str(d.get('login','')).strip().lower(); senha=str(d.get('senha','')); nome=str(d.get('nome','')).strip()
        if not login or not nome or len(senha)<8 or len(login)>80 or len(nome)>100: return jsonify(erro='Preencha os campos; senha com 8 caracteres.'),400
        if Motorista.query.filter_by(login=login).first(): return jsonify(erro='Login já existe.'),409
        db.session.add(Motorista(nome=nome,login=login,senha=generate_password_hash(senha))); db.session.commit(); return jsonify(ok=True)
    @bp.post('/login')
    def login():
        d=dados(); m=Motorista.query.filter_by(login=str(d.get('login','')).strip().lower()).first()
        if not m or not check_password_hash(m.senha,str(d.get('senha',''))): return jsonify(erro='Login ou senha inválidos.'),401
        session['moto_id']=m.id; return jsonify(ok=True)
    @bp.post('/logout')
    def logout():
        m=motorista(); m.online=False; m.push=None; db.session.commit(); session.pop('moto_id',None); return jsonify(ok=True)
    @bp.post('/online')
    def online():
        m=motorista(); m.online=dados().get('online') is True; db.session.commit(); return jsonify(ok=True)
    @bp.post('/push')
    def push():
        m=motorista(); token=str(dados().get('token',''))
        if not token or len(token)>4096: abort(400)
        m.push=token; db.session.commit(); return jsonify(ok=True)
    @bp.post('/gps')
    def gps():
        m=motorista()
        if not m.online: abort(403)
        try: lat=float(dados()['lat']); lon=float(dados()['lon'])
        except (KeyError,ValueError,TypeError): abort(400)
        if not (-90<=lat<=90 and -180<=lon<=180): abort(400)
        m.latitude=lat; m.longitude=lon; db.session.commit(); return jsonify(ok=True)
    def elegiveis():
        return Pedido.query.filter(Pedido.tipo_entrega=='propria', Pedido.status.in_(['Recebido','Em preparo','Pronto']), ~Pedido.id.in_(db.session.query(Entrega.pedido_id)))
    @bp.get('/dados')
    def painel():
        m=motorista(); agora=datetime.utcnow(); inicio=(agora-timedelta(hours=3)).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(hours=3)
        def item(p,e=None):
            r=dict(id=p.id,bairro=p.bairro,status=p.status,ganho=round(p.taxa_entrega,2),cliente=p.nome_cliente if e else None)
            if e: r.update(endereco=', '.join(filter(None,[p.rua,p.numero,p.bairro,p.cidade,p.estado,p.cep,p.complemento,p.referencia])),telefone=p.telefone,ganho=e.ganho)
            return r
        meus=[]; historico=[]; ganhos=0; total=0
        for e in Entrega.query.filter_by(motorista_id=m.id).order_by(Entrega.pedido_id.desc()).all():
            p=db.session.get(Pedido,e.pedido_id)
            if not p: continue
            if p.status in ('Entregue','Cancelado') or e.concluida:
                historico.append(dict(id=p.id,status=p.status,ganho=e.ganho))
                if e.concluida and e.concluida>=inicio and p.status=='Entregue': ganhos+=e.ganho; total+=1
            else: meus.append(item(p,e))
        return jsonify(nome=m.nome,online=m.online,disponiveis=[item(p) for p in elegiveis().order_by(Pedido.id.desc()).limit(50)] if m.online else [],meus=meus,historico=historico[:100],ganhos=round(ganhos,2),total=total)
    @bp.post('/aceitar/<int:id>')
    def aceitar(id):
        m=motorista()
        if not m.online: abort(403)
        # INSERT atômico: somente um entregador pode assumir cada pedido.
        r=db.session.execute(text("INSERT OR IGNORE INTO moto_entregas (pedido_id,motorista_id,ganho) SELECT id,:m,taxa_entrega FROM pedidos WHERE id=:p AND tipo_entrega='propria' AND status IN ('Recebido','Em preparo','Pronto')"),{'m':m.id,'p':id}); db.session.commit()
        if not r.rowcount: return jsonify(erro='Entrega indisponível.'),409
        return jsonify(ok=True)
    @bp.post('/status/<int:id>')
    def status(id):
        m=motorista(); e=db.session.get(Entrega,id); p=db.session.get(Pedido,id)
        if not e or not p or e.motorista_id!=m.id: abort(403)
        novo=dados().get('status'); trans={'Pronto':'Saiu para entrega','Saiu para entrega':'Entregue'}
        if trans.get(p.status)!=novo or not novo: return jsonify(erro='Aguarde a loja marcar o pedido como Pronto.'),409
        p.status=novo
        if novo=='Entregue': e.concluida=datetime.utcnow()
        db.session.commit(); avisar_cliente(p); return jsonify(ok=True)
    app.register_blueprint(bp)
    def notificar(pedido):
        if pedido.tipo_entrega!='propria': return
        from services.mobile import enviar
        for m in Motorista.query.filter_by(online=True).all():
            if m.push: enviar(app,'MOTOBOY',m.push,'Nova entrega','Abra o aplicativo para aceitar.')
    return notificar
