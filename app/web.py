#!/usr/bin/env python3
import os, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from jobbot import ensure_user, get_profile, get_history_obj, score_offer, get_offers, get_review_queue, get_applications
HOST=os.environ.get('JOBBOT_HOST','0.0.0.0'); PORT=int(os.environ.get('JOBBOT_PORT','8790')); TOKEN=os.environ.get('JOBBOT_WEB_TOKEN'); DEFAULT_USER=os.environ.get('JOBBOT_DEFAULT_USER','demo3')
HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JobBot</title><style>
:root{--bg:#0f172a;--card:#111827;--line:#1f2937;--text:#e5e7eb;--muted:#94a3b8;--accent:#3b82f6;--ok:#22c55e}
*{box-sizing:border-box}body{font-family:Inter,system-ui,sans-serif;background:linear-gradient(180deg,#0b1220,#0f172a);color:var(--text);margin:0;padding:18px}h1,h2,h3{margin:0 0 8px}a{color:#93c5fd;text-decoration:none}.hero{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:16px}.card{background:rgba(17,24,39,.95);border:1px solid var(--line);border-radius:18px;padding:16px;margin:12px 0;box-shadow:0 8px 24px rgba(0,0,0,.2)}.muted{color:var(--muted)}.pill{background:#1e293b;padding:4px 10px;border-radius:999px;font-size:12px;display:inline-block}.small{font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.offer{padding:10px 0;border-top:1px solid #172033}.offer:first-child{border-top:0}.score{font-weight:700;color:#bfdbfe}.stat{font-size:28px;font-weight:800}.topbar{display:flex;gap:8px;flex-wrap:wrap}.btn{background:var(--accent);color:white;border:0;padding:10px 14px;border-radius:12px;font-weight:600}.search{width:100%;padding:12px 14px;border-radius:14px;border:1px solid #334155;background:#0b1220;color:white}.section-title{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
</style></head><body>{body}</body></html>'''

def authorized(path):
    if not TOKEN: return True
    qs=urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
    return qs.get('token',[''])[0]==TOKEN

def render_user(user):
    ensure_user(user); profile=get_profile(user); offers=get_offers(user); queue=get_review_queue(user); history=get_history_obj(user)['events'][-12:]; apps=get_applications(user)[:12]; ranked=sorted([{**o, **score_offer(user,o)} for o in offers], key=lambda x:x['score'], reverse=True)[:12]
    b=[f'<div class="hero"><div><h1>JobBot</h1><div class="muted">Usuario: <b>{user}</b></div></div><div class="topbar"><span class="pill">Local app</span><span class="pill">SQLite</span><span class="pill">Learning</span></div></div>']
    b.append('<div class="card">')
    b.append(f"<h2>{profile.get('name') or '(sin nombre)'}</h2><div class='muted'>{profile.get('email') or ''}</div>")
    b.append(f"<div class='small muted' style='margin-top:8px'>Roles: {', '.join(profile.get('target_roles',[])) or '-'}</div>")
    b.append(f"<div class='small muted'>Skills: {', '.join(profile.get('skills',[])) or '-'}</div>")
    b.append('</div>')
    b.append('<div class="grid">')
    b.append(f"<div class='card'><div class='muted small'>Ofertas</div><div class='stat'>{len(offers)}</div></div>")
    b.append(f"<div class='card'><div class='muted small'>Review queue</div><div class='stat'>{len(queue)}</div></div>")
    b.append(f"<div class='card'><div class='muted small'>Aplicaciones</div><div class='stat'>{len(apps)}</div></div>")
    b.append('</div>')
    b.append('<div class="card"><div class="section-title"><h2>Top ofertas</h2><span class="pill">score + match</span></div>')
    for o in ranked:
        b.append(f"<div class='offer'><div><b>{o['title']}</b> · {o['company']}</div><div class='small'><span class='score'>{o['score']}</span> · <span class='muted'>{' · '.join(o['why']) or 'sin detalles'}</span></div></div>")
    b.append('</div>')
    b.append('<div class="grid">')
    b.append('<div class="card"><div class="section-title"><h2>Cola de revisión</h2><span class="pill">workflow</span></div>')
    for q in queue[:12]: b.append(f"<div class='offer'><b>{q['title']}</b><div class='small muted'>{q['company']} · {q['state']}</div></div>")
    b.append('</div>')
    b.append('<div class="card"><div class="section-title"><h2>Aplicaciones recientes</h2><span class="pill">assist apply</span></div>')
    for a in apps[:12]: b.append(f"<div class='offer'><b>{a.get('title') or a.get('offer_id') or 'evento'}</b><div class='small muted'>{a.get('status')} · {a.get('mode')}</div></div>")
    b.append('</div></div>')
    b.append('<div class="card"><div class="section-title"><h2>Historial</h2><span class="pill">últimos eventos</span></div>')
    for e in history: b.append(f"<div class='offer'><b>{e['type']}</b><div class='small muted'>{e['ts']}</div></div>")
    b.append('</div>')
    return HTML.format(body=''.join(b))

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if not authorized(self.path): self.send_response(401); self.end_headers(); self.wfile.write(b'unauthorized'); return
        qs=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); user=qs.get('user',[DEFAULT_USER])[0]
        if self.path.startswith('/health'): self.send_response(200); self.end_headers(); self.wfile.write(b'ok'); return
        try: html=render_user(user); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(html.encode('utf-8'))
        except Exception as e: self.send_response(500); self.end_headers(); self.wfile.write(f'error: {e}'.encode('utf-8'))
if __name__=='__main__': HTTPServer((HOST,PORT), H).serve_forever()
