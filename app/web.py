#!/usr/bin/env python3
import os, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from jobbot import ensure_user, get_profile, get_history_obj, score_offer, get_offers, get_review_queue, get_applications, user_dir
HOST=os.environ.get('JOBBOT_HOST','0.0.0.0'); PORT=int(os.environ.get('JOBBOT_PORT','8790')); TOKEN=os.environ.get('JOBBOT_WEB_TOKEN'); DEFAULT_USER=os.environ.get('JOBBOT_DEFAULT_USER','demo3')
HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JobBot</title><style>
:root{--bg:#0f172a;--card:#111827;--line:#1f2937;--text:#e5e7eb;--muted:#94a3b8;--accent:#3b82f6}
*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:linear-gradient(180deg,#0b1220,#0f172a);color:var(--text);margin:0;padding:18px}h1,h2,h3{margin:0 0 8px}.card{background:rgba(17,24,39,.95);border:1px solid var(--line);border-radius:18px;padding:16px;margin:12px 0}.muted{color:var(--muted)}.pill{background:#1e293b;padding:4px 10px;border-radius:999px;font-size:12px;display:inline-block}.small{font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}.offer{padding:10px 0;border-top:1px solid #172033}.offer:first-child{border-top:0}.score{font-weight:700;color:#bfdbfe}.stat{font-size:28px;font-weight:800}.hero{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:16px}.tabs a{margin-right:10px;color:#93c5fd;text-decoration:none}.pre{white-space:pre-wrap;background:#0b1220;border:1px solid #22304a;border-radius:14px;padding:12px;font-size:13px;max-height:380px;overflow:auto}
</style></head><body>{body}</body></html>'''

def authorized(path):
    if not TOKEN: return True
    qs=urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
    return qs.get('token',[''])[0]==TOKEN

def qp(path): return urllib.parse.parse_qs(urllib.parse.urlparse(path).query)

def read_generated(user, offer_id):
    ud=user_dir(user)
    candidates=[ud/f'tailored-{offer_id}.md', *ud.glob(f'generated-*-{offer_id}.md')]
    out=[]
    for p in candidates:
        if p.exists(): out.append((p.name, p.read_text(encoding='utf-8')))
    return out

def page_dashboard(user):
    profile=get_profile(user); offers=get_offers(user); queue=get_review_queue(user); history=get_history_obj(user)['events'][-12:]; apps=get_applications(user)[:12]; ranked=sorted([{**o, **score_offer(user,o)} for o in offers], key=lambda x:x['score'], reverse=True)[:12]
    b=[f'<div class="hero"><div><h1>JobBot</h1><div class="muted">Usuario: <b>{user}</b></div></div><div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/offers?user={user}">Offers</a><a href="/queue?user={user}">Queue</a><a href="/outputs?user={user}">Outputs</a></div></div>']
    b.append(f"<div class='card'><h2>{profile.get('name') or '(sin nombre)'}</h2><div class='muted'>{profile.get('email') or ''}</div><div class='small muted'>Roles: {', '.join(profile.get('target_roles',[])) or '-'}</div><div class='small muted'>Skills: {', '.join(profile.get('skills',[])) or '-'}</div></div>")
    b.append('<div class="grid">'); b.append(f"<div class='card'><div class='muted small'>Ofertas</div><div class='stat'>{len(offers)}</div></div>"); b.append(f"<div class='card'><div class='muted small'>Queue</div><div class='stat'>{len(queue)}</div></div>"); b.append(f"<div class='card'><div class='muted small'>Aplicaciones</div><div class='stat'>{len(apps)}</div></div>"); b.append('</div>')
    b.append('<div class="card"><h2>Top ofertas</h2>')
    for o in ranked: b.append(f"<div class='offer'><a href='/offer?user={user}&offer_id={o['id']}'><b>{o['title']}</b></a> · {o['company']} <span class='pill'>{o['score']}</span><div class='small muted'>{' · '.join(o['why']) or 'sin detalles'}</div></div>")
    b.append('</div><div class="card"><h2>Historial</h2>')
    for e in history: b.append(f"<div class='offer'><b>{e['type']}</b><div class='small muted'>{e['ts']}</div></div>")
    b.append('</div>')
    return HTML.replace('{body}', ''.join(b))

def page_offers(user):
    offers=sorted([{**o, **score_offer(user,o)} for o in get_offers(user)], key=lambda x:x['score'], reverse=True)
    b=[f'<div class="hero"><div><h1>Offers</h1><div class="muted">{user}</div></div><div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/queue?user={user}">Queue</a><a href="/outputs?user={user}">Outputs</a></div></div>']
    b.append('<div class="card"><h2>Todas las ofertas</h2>')
    for o in offers: b.append(f"<div class='offer'><a href='/offer?user={user}&offer_id={o['id']}'><b>{o['title']}</b></a> · {o['company']} <span class='pill'>{o['score']}</span><div class='small muted'>{' · '.join(o['why'])}</div></div>")
    b.append('</div>')
    return HTML.replace('{body}', ''.join(b))

def page_offer_detail(user, offer_id):
    offer=next((o for o in get_offers(user) if o['id']==offer_id), None)
    if not offer: return HTML.format(body='<div class="card"><h1>Offer not found</h1></div>')
    scored={**offer, **score_offer(user, offer)}; outputs=read_generated(user, offer_id)
    b=[f'<div class="hero"><div><h1>{scored["title"]}</h1><div class="muted">{scored["company"]}</div></div><div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/offers?user={user}">Offers</a><a href="/queue?user={user}">Queue</a></div></div>']
    b.append(f"<div class='card'><div class='small'>Score <span class='pill'>{scored['score']}</span></div><div class='small muted'>{' · '.join(scored['why'])}</div><div class='small muted' style='margin-top:10px'>{scored['description']}</div></div>")
    b.append('<div class="card"><h2>Qué mirar</h2>')
    for k,v in scored['components'].items(): b.append(f"<div class='offer'><b>{k}</b><div class='small muted'>{v}</div></div>")
    b.append('</div>')
    if outputs:
        for name, content in outputs:
            b.append(f"<div class='card'><h2>{name}</h2><div class='pre'>{content}</div></div>")
    return HTML.replace('{body}', ''.join(b))

def page_queue(user):
    queue=get_review_queue(user)
    b=[f'<div class="hero"><div><h1>Queue</h1><div class="muted">{user}</div></div><div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/offers?user={user}">Offers</a><a href="/outputs?user={user}">Outputs</a></div></div><div class="card"><h2>Cola de revisión</h2>']
    for q in queue: b.append(f"<div class='offer'><a href='/offer?user={user}&offer_id={q['offer_id']}'><b>{q['title']}</b></a><div class='small muted'>{q['company']} · {q['state']} · {q['score']}</div></div>")
    b.append('</div>')
    return HTML.replace('{body}', ''.join(b))

def page_outputs(user):
    files=sorted(user_dir(user).glob('*.md'))
    b=[f'<div class="hero"><div><h1>Outputs</h1><div class="muted">{user}</div></div><div class="tabs"><a href="/?user={user}">Dashboard</a><a href="/offers?user={user}">Offers</a><a href="/queue?user={user}">Queue</a></div></div><div class="card"><h2>Archivos generados</h2>']
    for f in files[:50]: b.append(f"<div class='offer'><b>{f.name}</b><div class='small muted'>{f}</div></div>")
    b.append('</div>')
    return HTML.replace('{body}', ''.join(b))

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if not authorized(self.path): self.send_response(401); self.end_headers(); self.wfile.write(b'unauthorized'); return
        q=qp(self.path); user=q.get('user',[DEFAULT_USER])[0]
        if self.path.startswith('/health'): self.send_response(200); self.end_headers(); self.wfile.write(b'ok'); return
        try:
            if self.path.startswith('/offers'): html=page_offers(user)
            elif self.path.startswith('/offer'): html=page_offer_detail(user, q.get('offer_id',[''])[0])
            elif self.path.startswith('/queue'): html=page_queue(user)
            elif self.path.startswith('/outputs'): html=page_outputs(user)
            else: html=page_dashboard(user)
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(html.encode('utf-8'))
        except Exception as e:
            self.send_response(500); self.end_headers(); self.wfile.write(f'error: {e}'.encode('utf-8'))
if __name__=='__main__': HTTPServer((HOST,PORT), H).serve_forever()
