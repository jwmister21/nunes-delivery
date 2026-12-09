import os, secrets, hmac, hashlib
from flask import request, session, redirect, url_for, render_template, abort, flash

def instalar_admin(app):
    def credenciais():
        return os.getenv('ADMIN_LOGIN','admin'), os.getenv('ADMIN_PASSWORD','')
    def assinatura():
        login, senha = credenciais()
        if len(senha)<16 or len(os.getenv('SECRET_KEY',''))<32: return None
        return hmac.new(app.secret_key.encode(), (login+'\0'+senha).encode(), hashlib.sha256).hexdigest()
    def csrf():
        if not session.get('admin_csrf'): session['admin_csrf']=secrets.token_urlsafe(32)
        return session['admin_csrf']
    app.jinja_env.globals['admin_csrf']=csrf
    def validar_csrf():
        if not session.get('admin_csrf') or not hmac.compare_digest(session['admin_csrf'], request.form.get('csrf','')): abort(403)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=bool(os.getenv('RAILWAY_ENVIRONMENT') or os.getenv('RAILWAY_ENVIRONMENT_NAME')))
    @app.before_request
    def proteger_admin():
        if not (request.path=='/admin' or request.path.startswith('/admin/')): return
        if request.endpoint=='admin_login': return
        sig=assinatura()
        if not sig or not hmac.compare_digest(session.get('admin_auth',''),sig):
            if request.method!='GET' or request.path=='/admin/alertas-pedidos': abort(401)
            return redirect(url_for('admin_login'))
        if request.method=='POST':
            origin=request.headers.get('Origin')
            if request.headers.get('Sec-Fetch-Site')=='cross-site' or (origin and origin.split('://',1)[-1]!=request.host): abort(403)
    @app.route('/admin/login',methods=['GET','POST'])
    def admin_login():
        erro=None
        if request.method=='POST':
            validar_csrf()
            login, senha=credenciais(); sig=assinatura()
            if sig and hmac.compare_digest(request.form.get('login','').encode(),login.encode()) and hmac.compare_digest(request.form.get('senha','').encode(),senha.encode()):
                session.pop('admin_csrf',None); session['admin_auth']=sig
                return redirect(url_for('admin_dashboard'))
            erro='Login ou senha inválidos.'
        return render_template('admin/login.html',erro=erro, configurado=bool(assinatura()))
    @app.post('/admin/sair')
    def admin_sair():
        validar_csrf(); session.pop('admin_auth',None); session.pop('admin_csrf',None)
        return redirect(url_for('admin_login'))
    return validar_csrf
