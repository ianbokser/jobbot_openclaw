#!/usr/bin/env python3
import os, sqlite3, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from jobbot import ensure_user, get_profile, get_history_obj, score_offer, get_offers, get_review_queue, get_applications
HOST=os.environ.get('JOBBOT_HOST','0.0.0.0'); PORT=int(os.environ.get('JOBBOT_PORT','8790')); TOKEN=os.environ.get('JOBBOT_WEB_TOKEN'); DEFAULT_USER=os.environ.get('JOBBOT_DEFAULT_USER','demo3')
HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JobBot</title><style>body{font-family:system-ui;background:#0f172a;color:#e2e8f0;margin:0;padding:16px}h1,h2{margin:8px 0}.card{background:#111827;border:1px solid #1f2937;border-radius:14px;padding:14px;margin:12px 0}.muted{color:#94a3b8}.pill{background:#1e293b;padding:4px 8px;border-radius:999px;font-size:12px}.small{font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}</style></head><body>{body}</body></html>'''

def authorized(path):
    if not TOKEN: return True
    qs=urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
    return qs.get('token',[''])[0]==TOKEN

def render_user(user):
    ensure_user(user); profile=get_profile(user); offers=get_offers(user); queue=get_review_queue(user); history=get_history_obj(user)['events'][-10:]; apps=get_applications(user)[:10]; ranked=sorted([{**o, **score_offer(user,o)} for o in offers], key=lambda x:x['score'], reverse=True)[:10]
    b=[f'<h1>JobBot · {user}</h1>']
    b.append('<div class="card"><h2>Perfil</h2>'); b.append(f"<div><b>{profile.get('name') or '(sin nombre)'}</b> · {profile.get('email') or ''}</div>"); b.append(f"<div class='small muted'>Roles: {', '.join(profile.get('target_roles',[]))}</div>"); b.append(f"<div class='small muted'>Skills: {', '.join(profile.get('skills',[]))}</div></div>")
    b.append('<div class="grid">'); b.append(f"<div class='card'><h2>Ofertas</h2><div>{len(offers)}</div></div>"); b.append(f"<div class='card'><h2>Review queue</h2><div>{len(queue)}</div></div>"); b.append(f"<div class='card'><h2>Aplicaciones</h2><div>{len(apps)}</div></div>"); b.append('</div>')
    b.append('<div class="card"><h2>Top ofertas</h2>')
    for o in ranked: b.append(f"<div style='margin:10px 0'><b>{o['title']}</b> · {o['company']} <span class='pill'>{o['score']}</span><div class='small muted'>{' · '.join(o['why'])}</div></div>")
    b.append('</div><div class="card"><h2>Cola de revisión</h2>')
    for q in queue[:15]: b.append(f"<div style='margin:10px 0'><b>{q['title']}</b> · {q['company']} <span class='pill'>{q['state']}</span></div>")
    b.append('</div><div class="card"><h2>Aplicaciones recientes</h2>')
    for a in apps[:10]: b.append(f"<div class='small'><b>{a.get('title') or a.get('offer_id') or 'evento'}</b> · <span class='muted'>{a.get('status')}</span></div>")
    b.append('</div><div class="card"><h2>Historial reciente</h2>')
    for e in history: b.append(f"<div class='small'><b>{e['type']}</b> · <span class='muted'>{e['ts']}</span></div>")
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
