#!/usr/bin/env python3
import os, sys, tempfile
from html import escape
sys.path.insert(0, '/jobbot/vendor')
from flask import Flask, request, redirect, Response
from pypdf import PdfReader
import docx
from jobbot import ensure_user, get_profile, get_history_obj, score_offer, get_offers, get_review_queue, get_applications, user_dir, update_user_state, get_onboarding, prefill_profile_from_cv_text, cv_path
HOST=os.environ.get('JOBBOT_HOST','0.0.0.0'); PORT=int(os.environ.get('JOBBOT_PORT','8790')); TOKEN=os.environ.get('JOBBOT_WEB_TOKEN'); DEFAULT_USER=os.environ.get('JOBBOT_DEFAULT_USER','newuser')
app=Flask(__name__)
HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JobBot</title><style>:root{--bg:#0f172a;--card:#111827;--line:#1f2937;--text:#e5e7eb;--muted:#94a3b8;--accent:#3b82f6}*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:linear-gradient(180deg,#0b1220,#0f172a);color:var(--text);margin:0;padding:18px}h1,h2,h3{margin:0 0 8px}.card{background:rgba(17,24,39,.95);border:1px solid var(--line);border-radius:18px;padding:16px;margin:12px 0}.muted{color:var(--muted)}.pill{background:#1e293b;padding:4px 10px;border-radius:999px;font-size:12px;display:inline-block}.small{font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.offer{padding:10px 0;border-top:1px solid #172033}.offer:first-child{border-top:0}.score{font-weight:700;color:#bfdbfe}.stat{font-size:28px;font-weight:800}.hero{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:16px}.tabs a{margin-right:10px;color:#93c5fd;text-decoration:none}.pre{white-space:pre-wrap;background:#0b1220;border:1px solid #22304a;border-radius:14px;padding:12px;font-size:13px;max-height:380px;overflow:auto}input,select,textarea{width:100%;padding:10px;margin:6px 0 12px;background:#0b1220;color:white;border:1px solid #334155;border-radius:10px}button{background:#3b82f6;color:white;border:0;padding:10px 14px;border-radius:12px}</style></head><body>{body}</body></html>'''

def authorized():
    if not TOKEN: return True
    return request.args.get('token','')==TOKEN

def render(body): return HTML.replace('{body}', body)
def nav(user): return f'<div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/setup?user={user}">Setup</a><a href="/offers?user={user}">Offers</a><a href="/queue?user={user}">Queue</a><a href="/outputs?user={user}">Outputs</a></div>'
def current_user(): return request.args.get('user', DEFAULT_USER)
def upload_dir(user): d=user_dir(user)/'uploads'; d.mkdir(parents=True, exist_ok=True); return d

def extract_cv_text(filename, raw):
    lower=filename.lower()
    if lower.endswith(('.txt','.md')): return raw.decode('utf-8', errors='replace')
    if lower.endswith('.pdf'):
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f: f.write(raw); path=f.name
        try: return '\n'.join(page.extract_text() or '' for page in PdfReader(path).pages)
        finally: os.unlink(path)
    if lower.endswith('.docx'):
        with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as f: f.write(raw); path=f.name
        try: return '\n'.join(p.text for p in docx.Document(path).paragraphs)
        finally: os.unlink(path)
    return raw.decode('utf-8', errors='replace')

def read_generated(user, offer_id):
    ud=user_dir(user); out=[]
    for p in [ud/f'tailored-{offer_id}.md', *ud.glob(f'generated-*-{offer_id}.md')]:
        if p.exists(): out.append((p.name,p.read_text(encoding='utf-8')))
    return out

@app.route('/health')
def health(): return 'ok'

@app.route('/setup', methods=['GET','POST'])
def setup():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); ensure_user(user)
    if request.method=='POST':
        profile=get_profile(user)
        profile['name']=request.form.get('name',''); profile['email']=request.form.get('email','')
        profile['target_roles']=[x.strip() for x in request.form.get('roles','').split(',') if x.strip()]
        profile['skills']=[x.strip() for x in request.form.get('skills','').split(',') if x.strip()]
        profile['seniority']=request.form.get('seniority','')
        profile['languages']=[x.strip() for x in request.form.get('languages','').split(',') if x.strip()]
        profile.setdefault('preferences', {})['locations']=[x.strip() for x in request.form.get('locations','').split(',') if x.strip()]
        profile['preferences']['remote']=request.form.get('remote','true')=='true'
        update_user_state(user, profile_json=profile, onboarding_json={'completed':True,'steps':['web_setup']})
        return redirect(f'/?user={user}')
    profile=get_profile(user); onboarding=get_onboarding(user); existing=cv_path(user).read_text(encoding='utf-8') if cv_path(user).exists() else ''
    body=f'''<div class="hero"><div><h1>Setup</h1><div class="muted">Usuario: <b>{escape(user)}</b></div></div>{nav(user)}</div>
    <div class="card"><h2>1. Sube o pega tu CV</h2><form method="POST" action="/prefill-cv?user={escape(user)}" enctype="multipart/form-data"><div class="small muted">Archivo CV (.pdf, .docx, .txt, .md)</div><input type="file" name="cv_file"><div class="small muted">O pega tu CV en texto/markdown</div><textarea name="cv_text" rows="14">{escape(existing)}</textarea><button type="submit">Autocompletar desde CV</button></form></div>
    <div class="card"><h2>2. Revisa tu perfil</h2><form method="POST" action="/setup?user={escape(user)}"><div class="small muted">Nombre</div><input name="name" value="{escape(profile.get('name',''))}"><div class="small muted">Email</div><input name="email" value="{escape(profile.get('email',''))}"><div class="small muted">Roles objetivo (coma)</div><input name="roles" value="{escape(', '.join(profile.get('target_roles',[])))}"><div class="small muted">Skills (coma)</div><input name="skills" value="{escape(', '.join(profile.get('skills',[])))}"><div class="small muted">Seniority</div><input name="seniority" value="{escape(profile.get('seniority',''))}"><div class="small muted">Idiomas (coma)</div><input name="languages" value="{escape(', '.join(profile.get('languages',[])))}"><div class="small muted">Ubicaciones (coma)</div><input name="locations" value="{escape(', '.join(profile.get('preferences',{}).get('locations',[])))}"><div class="small muted">Modalidad</div><select name="remote"><option value="true" {'selected' if profile.get('preferences',{}).get('remote',True) else ''}>Remoto</option><option value="false" {'selected' if not profile.get('preferences',{}).get('remote',True) else ''}>No remoto</option></select><button type="submit">Guardar setup</button></form><div class="small muted">Completado: {onboarding.get('completed')}</div></div>'''
    return render(body)

@app.route('/prefill-cv', methods=['POST'])
def prefill_cv():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); ensure_user(user)
    cv_text=''; file=request.files.get('cv_file')
    if file and file.filename:
        raw=file.read(); target=upload_dir(user)/file.filename; target.write_bytes(raw); cv_text=extract_cv_text(file.filename, raw)
    if not cv_text:
        cv_text=request.form.get('cv_text','')
    cv_path(user).write_text(cv_text, encoding='utf-8')
    result=prefill_profile_from_cv_text(cv_text, get_profile(user))
    update_user_state(user, profile_json=result['profile'], onboarding_json={'completed':False,'steps':['cv_prefill_done']})
    return redirect(f'/setup?user={user}')

@app.route('/')
def dashboard():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); ensure_user(user); profile=get_profile(user); offers=get_offers(user); queue=get_review_queue(user); history=get_history_obj(user)['events'][-12:]; apps=get_applications(user)[:12]; ranked=sorted([{**o, **score_offer(user,o)} for o in offers], key=lambda x:x['score'], reverse=True)[:12]
    if not profile.get('name') and not offers and not apps:
        return render(f'<div class="hero"><div><h1>JobBot</h1><div class="muted">Usuario: <b>{escape(user)}</b></div></div>{nav(user)}</div><div class="card"><h2>Tu espacio está vacío</h2><div class="muted">Proyecto listo para empezar sin datos heredados.</div><div style="margin-top:12px"><a href="/setup?user={escape(user)}"><button>Empezar setup</button></a></div></div>')
    b=[f'<div class="hero"><div><h1>JobBot</h1><div class="muted">Usuario: <b>{escape(user)}</b></div></div>{nav(user)}</div>']
    b.append(f"<div class='card'><h2>{escape(profile.get('name') or '(sin nombre)')}</h2><div class='muted'>{escape(profile.get('email') or '')}</div><div class='small muted'>Roles: {escape(', '.join(profile.get('target_roles',[])) or '-')}</div><div class='small muted'>Skills: {escape(', '.join(profile.get('skills',[])) or '-')}</div></div>")
    b.append('<div class="grid">'); b.append(f"<div class='card'><div class='muted small'>Ofertas</div><div class='stat'>{len(offers)}</div></div>"); b.append(f"<div class='card'><div class='muted small'>Queue</div><div class='stat'>{len(queue)}</div></div>"); b.append(f"<div class='card'><div class='muted small'>Aplicaciones</div><div class='stat'>{len(apps)}</div></div>"); b.append('</div><div class="card"><h2>Top ofertas</h2>')
    for o in ranked: b.append(f"<div class='offer'><a href='/offer?user={escape(user)}&offer_id={o['id']}'><b>{escape(o['title'])}</b></a> · {escape(o['company'])} <span class='pill'>{o['score']}</span><div class='small muted'>{escape(' · '.join(o['why']) or 'sin detalles')}</div></div>")
    b.append('</div><div class="card"><h2>Historial</h2>')
    for e in history: b.append(f"<div class='offer'><b>{escape(e['type'])}</b><div class='small muted'>{escape(e['ts'])}</div></div>")
    b.append('</div>'); return render(''.join(b))

@app.route('/offers')
def offers_page():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); offers=sorted([{**o, **score_offer(user,o)} for o in get_offers(user)], key=lambda x:x['score'], reverse=True); b=[f'<div class="hero"><div><h1>Offers</h1><div class="muted">{escape(user)}</div></div>{nav(user)}</div><div class="card"><h2>Todas las ofertas</h2>']
    for o in offers: b.append(f"<div class='offer'><a href='/offer?user={escape(user)}&offer_id={o['id']}'><b>{escape(o['title'])}</b></a> · {escape(o['company'])} <span class='pill'>{o['score']}</span><div class='small muted'>{escape(' · '.join(o['why']))}</div></div>")
    b.append('</div>'); return render(''.join(b))

@app.route('/offer')
def offer_detail():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); offer_id=request.args.get('offer_id',''); offer=next((o for o in get_offers(user) if o['id']==offer_id), None)
    if not offer: return render('<div class="card"><h1>Offer not found</h1></div>')
    scored={**offer, **score_offer(user, offer)}; outputs=read_generated(user, offer_id); b=[f'<div class="hero"><div><h1>{escape(scored["title"])}</h1><div class="muted">{escape(scored["company"])}</div></div>{nav(user)}</div>']
    b.append(f"<div class='card'><div class='small'>Score <span class='pill'>{scored['score']}</span></div><div class='small muted'>{escape(' · '.join(scored['why']))}</div><div class='small muted' style='margin-top:10px'>{escape(scored['description'])}</div></div><div class='card'><h2>Qué mirar</h2>")
    for k,v in scored['components'].items(): b.append(f"<div class='offer'><b>{escape(k)}</b><div class='small muted'>{escape(str(v))}</div></div>")
    b.append('</div>')
    for name, content in outputs: b.append(f"<div class='card'><h2>{escape(name)}</h2><div class='pre'>{escape(content)}</div></div>")
    return render(''.join(b))

@app.route('/queue')
def queue_page():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); queue=get_review_queue(user); b=[f'<div class="hero"><div><h1>Queue</h1><div class="muted">{escape(user)}</div></div>{nav(user)}</div><div class="card"><h2>Cola de revisión</h2>']
    for q in queue: b.append(f"<div class='offer'><a href='/offer?user={escape(user)}&offer_id={q['offer_id']}'><b>{escape(q['title'])}</b></a><div class='small muted'>{escape(q['company'])} · {escape(q['state'])} · {q['score']}</div></div>")
    b.append('</div>'); return render(''.join(b))

@app.route('/outputs')
def outputs_page():
    if not authorized(): return Response('unauthorized', status=401)
    user=current_user(); files=sorted(user_dir(user).glob('*.md')); b=[f'<div class="hero"><div><h1>Outputs</h1><div class="muted">{escape(user)}</div></div>{nav(user)}</div><div class="card"><h2>Archivos generados</h2>']
    for f in files[:50]: b.append(f"<div class='offer'><b>{escape(f.name)}</b><div class='small muted'>{escape(str(f))}</div></div>")
    b.append('</div>'); return render(''.join(b))

if __name__=='__main__':
    app.run(host=HOST, port=PORT, debug=False)
