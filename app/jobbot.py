#!/usr/bin/env python3
import argparse, json, re, sqlite3, sys, uuid, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

BASE = Path('/jobbot')
DATA = BASE / 'data'
USERS = DATA / 'users'
TEMPLATES = BASE / 'templates'
LOGS = BASE / 'logs'
BACKUPS = BASE / 'backups'
DB_PATH = DATA / 'jobbot.db'
for p in [DATA, USERS, TEMPLATES, LOGS, BACKUPS]: p.mkdir(parents=True, exist_ok=True)

DEFAULT_PROFILE = {'name':'','email':'','target_roles':[],'skills':[],'seniority':'','languages':[],'base_cv_variants':{},'preferences':{'remote':True,'locations':[],'salary':None,'exclude_keywords':[]}}
DEFAULT_LEARNING = {'weights':{'role_match':1.0,'skill_match':1.0,'keyword_match':1.0,'location_match':0.5,'seniority_match':0.8,'language_match':0.6,'remote_match':0.7},'reason_adjustments':{'salary':{'location_match':-0.02},'remote':{'remote_match':0.08},'seniority':{'seniority_match':0.08},'stack':{'skill_match':0.08,'keyword_match':0.05},'company':{'role_match':0.02},'interest':{'role_match':0.06}},'history':[]}
DEFAULT_TEMPLATES = {'cover-letter.md':"# Carta base\n\nHola {{company}},\n\nMe interesa la posición de {{title}}.\n\nCreo que mi experiencia en {{skills}} puede aportar valor.\n\nSaludos,\n{{name}}\n",'message.md':"Hola {{company}}, vi la vacante de {{title}} y me interesa. Tengo experiencia en {{skills}}.\n",'answers.md':"# Respuestas base\n\n## ¿Por qué te interesa este rol?\nPorque encaja con mi experiencia y objetivos.\n"}
VALID_REASONS=['salary','remote','seniority','stack','company','interest']
REVIEW_STATES=['pending','approved','discarded','applied']
ASSIST_STATES=['draft','ready','sent']
REAL_OUTCOMES=['interview','rejected_after_apply','offer','ignored']

def now_iso(): return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def log_line(message):
    with (LOGS/'jobbot.log').open('a', encoding='utf-8') as f: f.write(f'[{now_iso()}] {message}\n')
def fail(message, code=1): log_line(f'ERROR {message}'); print(message, file=sys.stderr); raise SystemExit(code)
def user_dir(user_id): p=USERS/user_id; p.mkdir(parents=True, exist_ok=True); return p
def cv_path(user_id): return user_dir(user_id)/'cv-base.md'
def ensure_global_templates():
    for name, content in DEFAULT_TEMPLATES.items():
        p=TEMPLATES/name
        if not p.exists(): p.write_text(content, encoding='utf-8')
def db_conn(): conn=sqlite3.connect(DB_PATH); conn.row_factory=sqlite3.Row; return conn

def init_db():
    conn=db_conn(); c=conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, created_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS user_state (user_id TEXT PRIMARY KEY, profile_json TEXT NOT NULL, learning_json TEXT NOT NULL, onboarding_json TEXT NOT NULL, templates_json TEXT NOT NULL, history_json TEXT NOT NULL, sources_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS offers (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, company TEXT NOT NULL, url TEXT, description TEXT, location TEXT, remote INTEGER, salary TEXT, languages_json TEXT, source TEXT, created_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS applications (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, offer_id TEXT, queue_id TEXT, title TEXT, company TEXT, mode TEXT, status TEXT, notes TEXT, created_at TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS review_queue (queue_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, offer_id TEXT NOT NULL, title TEXT, company TEXT, score REAL, why_json TEXT, state TEXT, created_at TEXT NOT NULL, updated_at TEXT)')
    conn.commit(); conn.close()

def migrate_user_json_to_db(user_id):
    conn=db_conn(); row=conn.execute('SELECT 1 FROM user_state WHERE user_id=?',(user_id,)).fetchone()
    if row: conn.close(); return
    ud=user_dir(user_id)
    def r(name, default):
        p=ud/name
        if p.exists(): return json.loads(p.read_text(encoding='utf-8'))
        return default
    conn.execute('INSERT OR REPLACE INTO user_state (user_id,profile_json,learning_json,onboarding_json,templates_json,history_json,sources_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)', (user_id,json.dumps(r('profile.json',DEFAULT_PROFILE), ensure_ascii=False),json.dumps(r('learning.json',DEFAULT_LEARNING), ensure_ascii=False),json.dumps(r('onboarding.json',{'completed':False,'steps':[]}), ensure_ascii=False),json.dumps(r('templates.json',{'templates':{}}), ensure_ascii=False),json.dumps(r('history.json',{'events':[]}), ensure_ascii=False),json.dumps(r('sources.json',{'sources':[]}), ensure_ascii=False),now_iso(),now_iso()))
    conn.commit(); conn.close()

def ensure_user(user_id):
    init_db(); ensure_global_templates(); user_dir(user_id)
    conn=db_conn(); conn.execute('INSERT OR IGNORE INTO users (id, created_at) VALUES (?,?)',(user_id,now_iso())); conn.commit(); conn.close(); migrate_user_json_to_db(user_id)

def get_user_state(user_id):
    ensure_user(user_id); conn=db_conn(); row=conn.execute('SELECT * FROM user_state WHERE user_id=?',(user_id,)).fetchone(); conn.close(); return dict(row)

def update_user_state(user_id, **fields):
    ensure_user(user_id); current=get_user_state(user_id)
    for k,v in fields.items(): current[k]=json.dumps(v, ensure_ascii=False) if isinstance(v,(dict,list)) else v
    current['updated_at']=now_iso(); conn=db_conn(); conn.execute('UPDATE user_state SET profile_json=?, learning_json=?, onboarding_json=?, templates_json=?, history_json=?, sources_json=?, updated_at=? WHERE user_id=?',(current['profile_json'],current['learning_json'],current['onboarding_json'],current['templates_json'],current['history_json'],current['sources_json'],current['updated_at'],user_id)); conn.commit(); conn.close()

def get_profile(user_id): return json.loads(get_user_state(user_id)['profile_json'])
def get_learning(user_id): return json.loads(get_user_state(user_id)['learning_json'])
def get_onboarding(user_id): return json.loads(get_user_state(user_id)['onboarding_json'])
def get_templates(user_id): return json.loads(get_user_state(user_id)['templates_json'])
def get_history_obj(user_id): return json.loads(get_user_state(user_id)['history_json'])
def get_sources(user_id): return json.loads(get_user_state(user_id)['sources_json'])
def append_history(user_id, event_type, payload): hist=get_history_obj(user_id); hist['events'].append({'ts':now_iso(),'type':event_type,'payload':payload}); update_user_state(user_id, history_json=hist)
def tokenize(text): text=(text or '').lower(); text=re.sub(r'[^a-z0-9áéíóúñ#+./ -]+',' ',text); return [t for t in text.split() if t]

def get_offers(user_id):
    conn=db_conn(); rows=conn.execute('SELECT * FROM offers WHERE user_id=? ORDER BY created_at DESC',(user_id,)).fetchall(); conn.close(); out=[]
    for r in rows: d=dict(r); d['languages']=json.loads(d.pop('languages_json') or '[]'); d['remote']=None if d['remote'] is None else bool(d['remote']); out.append(d)
    return out

def get_applications(user_id): conn=db_conn(); rows=conn.execute('SELECT * FROM applications WHERE user_id=? ORDER BY created_at DESC',(user_id,)).fetchall(); conn.close(); return [dict(r) for r in rows]
def get_review_queue(user_id): conn=db_conn(); rows=conn.execute('SELECT * FROM review_queue WHERE user_id=? ORDER BY created_at DESC',(user_id,)).fetchall(); conn.close(); out=[]; [out.append({**dict(r), 'why':json.loads(dict(r).pop('why_json') or '[]')}) for r in rows]; return out



def prefill_profile_from_cv_text(cv_text, existing=None):
    existing = existing or DEFAULT_PROFILE.copy()
    lines=[l.strip() for l in cv_text.splitlines() if l.strip()]
    profile=json.loads(json.dumps(existing, ensure_ascii=False))
    confidence={}
    if lines and not profile.get('name'):
        first=lines[0]
        if len(first.split())<=5 and '@' not in first:
            profile['name']=first
            confidence['name']='medium'
    m=re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', cv_text)
    if m and not profile.get('email'):
        profile['email']=m.group(0)
        confidence['email']='high'
    skills_bank=['python','sql','docker','api','javascript','typescript','react','node','java','c#','aws','gcp','azure','linux','git','postgresql','mysql','django','flask','fastapi','pandas','excel','power bi']
    found=[s for s in skills_bank if s.lower() in cv_text.lower()]
    if found and not profile.get('skills'):
        profile['skills']=sorted(set(found))
        confidence['skills']='medium'
    roles=[]
    role_map=['backend','python developer','software developer','full stack','data analyst','data engineer','devops']
    low=cv_text.lower()
    for r in role_map:
        key=r.replace(' developer','')
        if key in low or r in low:
            roles.append(r)
    if roles and not profile.get('target_roles'):
        profile['target_roles']=sorted(set(roles))
        confidence['target_roles']='low'
    langs=[]
    for lang in ['español','spanish','inglés','ingles','english','portugués','portugues','portuguese']:
        if lang in low: langs.append(lang)
    if langs and not profile.get('languages'):
        normalized=[]
        for l in langs:
            if l in ['español','spanish']: normalized.append('es')
            elif l in ['inglés','ingles','english']: normalized.append('en')
            elif l in ['portugués','portugues','portuguese']: normalized.append('pt')
        profile['languages']=sorted(set(normalized))
        confidence['languages']='medium'
    for s in ['junior','semi senior','semisenior','senior','lead']:
        if s in low and not profile.get('seniority'):
            profile['seniority']=s
            confidence['seniority']='low'
            break
    return {'profile': profile, 'confidence': confidence}

def prefill_from_cv(args):
    ensure_user(args.user)
    src=Path(args.file)
    src.exists() or fail('CV file not found')
    cv_text=src.read_text(encoding='utf-8', errors='replace')
    cv_path(args.user).write_text(cv_text, encoding='utf-8')
    existing=get_profile(args.user)
    result=prefill_profile_from_cv_text(cv_text, existing)
    update_user_state(args.user, profile_json=result['profile'], onboarding_json={'completed':False,'steps':['cv_prefill_done']})
    append_history(args.user,'prefill_from_cv',{'file':args.file,'confidence':result['confidence']})
    print(json.dumps(result, ensure_ascii=False, indent=2))

def set_profile(args):
    profile=get_profile(args.user)
    if args.name is not None: profile['name']=args.name
    if args.email is not None: profile['email']=args.email
    if args.roles: profile['target_roles']=args.roles
    if args.skills: profile['skills']=args.skills
    if args.seniority is not None: profile['seniority']=args.seniority
    if args.languages: profile['languages']=args.languages
    if args.locations is not None: profile['preferences']['locations']=args.locations
    if args.remote is not None: profile['preferences']['remote']=args.remote=='true'
    update_user_state(args.user, profile_json=profile); append_history(args.user,'set_profile',{'profile_updated':True}); print('OK')

def start_onboarding(args): data={'completed':False,'steps':['create_profile','import_cv','review_templates','add_sources']}; update_user_state(args.user, onboarding_json=data); append_history(args.user,'start_onboarding',{}); print(json.dumps(data, ensure_ascii=False, indent=2))
def complete_onboarding(args): data=get_onboarding(args.user); data['completed']=True; update_user_state(args.user, onboarding_json=data); append_history(args.user,'complete_onboarding',{}); print('OK')
def import_cv(args): src=Path(args.file); src.exists() or fail('CV file not found'); cv_path(args.user).write_text(src.read_text(encoding='utf-8'), encoding='utf-8'); append_history(args.user,'import_cv',{'file':args.file}); print('OK')
def save_cv_variant(args): src=Path(args.file); src.exists() or fail('Variant file not found'); profile=get_profile(args.user); key=args.variant.strip().lower(); vf=user_dir(args.user)/f'cv-{key}.md'; vf.write_text(src.read_text(encoding='utf-8'), encoding='utf-8'); profile['base_cv_variants'][key]=str(vf); update_user_state(args.user, profile_json=profile); append_history(args.user,'save_cv_variant',{'variant':key}); print('OK')
def import_profile_json(args): src=Path(args.file); src.exists() or fail('Profile file not found'); profile=get_profile(args.user); profile.update(json.loads(src.read_text(encoding='utf-8'))); update_user_state(args.user, profile_json=profile); append_history(args.user,'import_profile_json',{'file':args.file}); print('OK')
def list_users(args): print(json.dumps({'users':sorted([p.name for p in USERS.iterdir() if p.is_dir()])}, ensure_ascii=False, indent=2))

def backup_user_data_inner(user_id):
    ensure_user(user_id); out=BACKUPS/f"{user_id}-{now_iso().replace(':','').replace('-','')}"; out.mkdir(parents=True, exist_ok=True)
    state={'profile':get_profile(user_id),'learning':get_learning(user_id),'onboarding':get_onboarding(user_id),'templates':get_templates(user_id),'history':get_history_obj(user_id),'sources':get_sources(user_id),'offers':get_offers(user_id),'applications':get_applications(user_id),'review_queue':get_review_queue(user_id)}
    (out/'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    if cv_path(user_id).exists(): (out/'cv-base.md').write_text(cv_path(user_id).read_text(encoding='utf-8'), encoding='utf-8')
    return out

def reset_user(args): backup_user_data_inner(args.user); conn=db_conn(); conn.execute('DELETE FROM offers WHERE user_id=?',(args.user,)); conn.execute('DELETE FROM applications WHERE user_id=?',(args.user,)); conn.execute('DELETE FROM review_queue WHERE user_id=?',(args.user,)); conn.execute('DELETE FROM user_state WHERE user_id=?',(args.user,)); conn.commit(); conn.close(); u=user_dir(args.user); [c.unlink() for c in u.iterdir() if c.is_file()]; ensure_user(args.user); append_history(args.user,'reset_user',{}); print('OK')
def list_templates(args): print(json.dumps({'global':sorted([p.name for p in TEMPLATES.iterdir() if p.is_file()]),'user':get_templates(args.user).get('templates',{})}, ensure_ascii=False, indent=2))
def set_template(args): (args.file or args.content) or fail('Need --file or --content'); data=get_templates(args.user); content=Path(args.file).read_text(encoding='utf-8') if args.file else args.content; data['templates'][args.name]=content; update_user_state(args.user, templates_json=data); append_history(args.user,'set_template',{'name':args.name}); print('OK')
def render_template_text(text, ctx):
    for k,v in ctx.items(): text=text.replace('{{'+k+'}}', str(v))
    return text

def generate_message(args):
    offer=next((o for o in get_offers(args.user) if o['id']==args.offer_id), None); offer or fail('Offer not found'); profile=get_profile(args.user); templates=get_templates(args.user).get('templates',{})
    text=templates.get(args.template)
    if text is None:
        gp=TEMPLATES/args.template; gp.exists() or fail('Template not found'); text=gp.read_text(encoding='utf-8')
    rendered=render_template_text(text, {'name':profile.get('name',''),'company':offer.get('company',''),'title':offer.get('title',''),'skills':', '.join(profile.get('skills',[])[:6])})
    out=user_dir(args.user)/f"generated-{args.template.replace('.','-')}-{args.offer_id}.md"; out.write_text(rendered, encoding='utf-8'); append_history(args.user,'generate_message',{'template':args.template,'offer_id':args.offer_id,'file':str(out)}); print(str(out))

def offer_exists(user_id, title, company, url): conn=db_conn(); row=conn.execute('SELECT 1 FROM offers WHERE user_id=? AND lower(title)=? AND lower(company)=? AND lower(coalesce(url,""))=? LIMIT 1',(user_id,title.strip().lower(),company.strip().lower(),(url or '').strip().lower())).fetchone(); conn.close(); return row is not None



def is_low_quality_offer(offer):
    title=(offer.get('title') or '').strip()
    url=(offer.get('url') or '').strip().lower()
    if not title: return True
    low=title.lower()
    if low in {'apply','lever job','greenhouse job'}: return True
    if re.fullmatch(r'[0-9]+', title): return True
    if re.fullmatch(r'[0-9a-fA-F\- ]{8,}', title): return True
    if 'jobs.lever.co/' in url and url.rstrip('/').count('/') <= 3: return True
    if 'boards.greenhouse.io/' in url and '/jobs/' not in url: return True
    return False

def add_offer_record(user_id, offer):
    if is_low_quality_offer(offer): return None
    if offer_exists(user_id, offer['title'], offer['company'], offer.get('url','')): return None
    conn=db_conn(); conn.execute('INSERT INTO offers (id,user_id,title,company,url,description,location,remote,salary,languages_json,source,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(offer['id'],user_id,offer['title'],offer['company'],offer['url'],offer['description'],offer['location'],None if offer['remote'] is None else int(bool(offer['remote'])),offer['salary'],json.dumps(offer['languages'], ensure_ascii=False),offer['source'],offer['created_at'])); conn.commit(); conn.close(); append_history(user_id,'add_offer',{'offer_id':offer['id'],'title':offer['title']}); return offer

def add_offer(args): offer={'id':uuid.uuid4().hex[:10],'title':args.title,'company':args.company,'url':args.url,'description':args.description,'location':args.location or '','remote':args.remote=='true' if args.remote else None,'salary':args.salary,'languages':args.languages or [],'source':args.source or 'manual','created_at':now_iso()}; saved=add_offer_record(args.user, offer); print(json.dumps({'ok':bool(saved),'offer':saved or offer,'duplicate':saved is None}, ensure_ascii=False, indent=2))
def add_source(args): data=get_sources(args.user); source={'id':uuid.uuid4().hex[:8],'kind':args.kind,'url':args.url,'label':args.label or args.url}; data['sources'].append(source); update_user_state(args.user, sources_json=data); append_history(args.user,'add_source',source); print(json.dumps(source, ensure_ascii=False, indent=2))
def fetch_url(url): req=urllib.request.Request(url, headers={'User-Agent':'JobBot/1.0'}); return urllib.request.urlopen(req, timeout=20).read().decode('utf-8', errors='replace')

def parse_generic_jobs_html(url, html):
    text=re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',html))[:400]
    return [{'id':uuid.uuid4().hex[:10],'title':f'Imported from {url}','company':'web-source','url':url,'description':text,'location':'','remote':None,'salary':None,'languages':[],'source':url,'created_at':now_iso()}]

def extract_location(text):
    text=(text or '').lower()
    for loc in ['remote','remoto','argentina','buenos aires','madrid','barcelona','mexico','uruguay']:
        if loc in text: return loc
    return ''

def extract_seniority_tokens(text):
    text=(text or '').lower()
    hits=[]
    for s in ['junior','semi senior','semisenior','senior','lead','principal','intern']:
        if s in text: hits.append(s)
    return hits

def extract_languages_tokens(text):
    text=(text or '').lower()
    hits=[]
    for s in ['english','inglés','ingles','spanish','español','espanol','portuguese','portugués']:
        if s in text: hits.append(s)
    return hits

def parse_greenhouse_jobs(url, html):
    out=[]
    links=re.findall(r'href=["\']([^"\']+/jobs/[^"\']+)["\']', html, re.I)
    for link in links[:30]:
        slug=link.rstrip('/').split('/')[-1]
        raw=slug.replace('-', ' ')
        if re.fullmatch(r'[0-9a-fA-F-]{8,}', slug):
            title='Greenhouse Job'
        else:
            title=raw.title() or 'Greenhouse Job'
        if link.startswith('/'): link='https://boards.greenhouse.io'+link
        out.append({'id':uuid.uuid4().hex[:10],'title':title.strip(),'company':'greenhouse','url':link,'description':'Imported from Greenhouse board','location':extract_location(raw),'remote':('remote' in raw.lower()),'salary':None,'languages':extract_languages_tokens(raw),'source':url,'created_at':now_iso()})
    return out

def parse_lever_jobs(url, html):
    out=[]
    matches=re.findall(r'href=["\']([^"\']+lever.co/[^"\']+)["\'][^>]*>(.*?)<', html, re.I|re.S)
    if matches:
        for link, label in matches[:30]:
            label=re.sub('<[^>]+>',' ',label)
            label=re.sub(r'\s+',' ',label).strip()
            slug=link.rstrip('/').split('/')[-1]
            raw=slug.replace('-', ' ')
            title=label if label and len(label) < 140 else raw.title()
            if re.fullmatch(r'[0-9a-fA-F-]{8,}', slug) and not label:
                title='Lever Job'
            out.append({'id':uuid.uuid4().hex[:10],'title':title,'company':'lever','url':link,'description':'Imported from Lever board','location':extract_location(title+' '+raw),'remote':('remote' in (title+' '+raw).lower()),'salary':None,'languages':extract_languages_tokens(title+' '+raw),'source':url,'created_at':now_iso()})
        return out
    links=re.findall(r'href=["\']([^"\']+lever.co/[^"\']+)["\']', html, re.I)
    for link in links[:30]:
        slug=link.rstrip('/').split('/')[-1]
        raw=slug.replace('-', ' ')
        title='Lever Job' if re.fullmatch(r'[0-9a-fA-F-]{8,}', slug) else raw.title()
        out.append({'id':uuid.uuid4().hex[:10],'title':title,'company':'lever','url':link,'description':'Imported from Lever board','location':extract_location(raw),'remote':('remote' in raw.lower()),'salary':None,'languages':extract_languages_tokens(raw),'source':url,'created_at':now_iso()})
    return out

def ingest_rss(user_id, source):
    root=ET.fromstring(fetch_url(source['url'])); items=root.findall('.//item'); added=[]
    for item in items[:20]:
        title=(item.findtext('title') or '').strip(); link=(item.findtext('link') or '').strip(); description=(item.findtext('description') or '').strip()
        if not title: continue
        clean_desc=re.sub('<[^>]+>',' ',description)
        combined=(title+' '+clean_desc)
        saved=add_offer_record(user_id, {'id':uuid.uuid4().hex[:10],'title':title,'company':source.get('label','rss'),'url':link,'description':clean_desc,'location':extract_location(combined),'remote':('remote' in combined.lower() or 'remoto' in combined.lower()),'salary':None,'languages':extract_languages_tokens(combined),'source':source['url'],'created_at':now_iso()})
        if saved: added.append(saved)
    return added

def ingest_web(user_id, source):
    html=fetch_url(source['url'])
    if 'greenhouse.io' in source['url']: offers=parse_greenhouse_jobs(source['url'], html)
    elif 'lever.co' in source['url']: offers=parse_lever_jobs(source['url'], html)
    else: offers=parse_generic_jobs_html(source['url'], html)
    added=[]
    for offer in offers[:20]:
        saved=add_offer_record(user_id, offer)
        if saved: added.append(saved)
    return added

def ingest_sources(args):
    sources=get_sources(args.user).get('sources',[]); added=[]; errors=[]
    for src in sources:
        try:
            if src['kind']=='rss': added.extend(ingest_rss(args.user, src))
            elif src['kind']=='web': added.extend(ingest_web(args.user, src))
            else: errors.append({'source':src,'error':'unsupported source kind'})
        except Exception as e: errors.append({'source':src,'error':str(e)})
    append_history(args.user,'ingest_sources',{'added':len(added),'errors':len(errors)}); print(json.dumps({'added':len(added),'errors':errors}, ensure_ascii=False, indent=2))

def infer_variant(profile, offer): hay=(offer['title']+' '+offer['description']).lower();
    

def infer_variant(profile, offer):
    hay=(offer['title']+' '+offer['description']).lower()
    for key in profile.get('base_cv_variants', {}):
        if key in hay: return key
    if 'data' in hay: return 'data'
    if 'backend' in hay or 'python' in hay: return 'backend'
    return None

def score_offer(user_id, offer):
    profile=get_profile(user_id); learning=get_learning(user_id); weights=learning['weights']; hay=(offer['title']+' '+offer['description']).lower(); role_match=sum(1 for r in profile['target_roles'] if r.lower() in hay); skill_match=sum(1 for s in profile['skills'] if s.lower() in hay); cv_text=cv_path(user_id).read_text(encoding='utf-8') if cv_path(user_id).exists() else ''; keyword_match=len(set(tokenize(offer['description'])) & set(tokenize(cv_text))); location_match=1 if (not profile['preferences']['locations'] or any(l.lower() in offer['location'].lower() for l in profile['preferences']['locations'])) else 0; seniority_match=1 if (not profile['seniority'] or profile['seniority'].lower() in hay) else 0; language_match=sum(1 for l in profile['languages'] if l.lower() in ' '.join(offer.get('languages',[])).lower()); remote_pref=profile['preferences'].get('remote', True); remote_match=1 if (offer.get('remote') is None or offer.get('remote')==remote_pref) else 0; exclude_hits=[x for x in profile['preferences'].get('exclude_keywords',[]) if x.lower() in hay]; penalty=len(exclude_hits)*0.5; score=(role_match*weights['role_match']+skill_match*weights['skill_match']+min(keyword_match/20,1.0)*weights['keyword_match']+location_match*weights['location_match']+seniority_match*weights['seniority_match']+min(language_match,1)*weights['language_match']+remote_match*weights['remote_match']-penalty); reasons=[]
    if role_match: reasons.append('coincide rol')
    if skill_match: reasons.append('coinciden skills')
    if seniority_match: reasons.append('seniority compatible')
    if remote_match: reasons.append('modalidad compatible')
    if location_match: reasons.append('ubicación compatible')
    if language_match: reasons.append('idioma compatible')
    if penalty: reasons.append('penalización por exclude keywords')
    return {'score':round(score,3),'components':{'role_match':role_match,'skill_match':skill_match,'keyword_match':keyword_match,'location_match':location_match,'seniority_match':seniority_match,'language_match':language_match,'remote_match':remote_match,'penalty':penalty},'why':reasons,'suggested_cv_variant':infer_variant(profile, offer)}

def rank_offers(args): ranked=[{**o, **score_offer(args.user,o)} for o in get_offers(args.user)]; ranked.sort(key=lambda x:x['score'], reverse=True); print(json.dumps({'offers':ranked}, ensure_ascii=False, indent=2))

def build_review_queue(args):
    ranked=[{**o, **score_offer(args.user,o)} for o in get_offers(args.user)]; ranked.sort(key=lambda x:x['score'], reverse=True); existing={i['offer_id'] for i in get_review_queue(args.user)}; conn=db_conn(); added=0
    for item in ranked[:args.limit]:
        if item['id'] in existing: continue
        conn.execute('INSERT INTO review_queue (queue_id,user_id,offer_id,title,company,score,why_json,state,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex[:8],args.user,item['id'],item['title'],item['company'],item['score'],json.dumps(item['why'], ensure_ascii=False),'pending',now_iso(),None)); added+=1
    conn.commit(); conn.close(); append_history(args.user,'build_review_queue',{'added':added,'count':len(get_review_queue(args.user))}); print(json.dumps({'items':get_review_queue(args.user)}, ensure_ascii=False, indent=2))

def review_queue(args): print(json.dumps({'items':get_review_queue(args.user)}, ensure_ascii=False, indent=2))
def update_review(args): conn=db_conn(); cur=conn.execute('UPDATE review_queue SET state=?, updated_at=? WHERE queue_id=? AND user_id=?',(args.state,now_iso(),args.queue_id,args.user)); conn.commit(); conn.close(); cur.rowcount or fail('Queue item not found'); append_history(args.user,'update_review',{'queue_id':args.queue_id,'state':args.state}); print('OK')

def tailor_cv(args):
    offer=next((o for o in get_offers(args.user) if o['id']==args.offer_id), None); offer or fail('Offer not found'); profile=get_profile(args.user); variant=args.variant or infer_variant(profile, offer); source_cv=cv_path(args.user)
    if variant and variant in profile.get('base_cv_variants', {}): source_cv=Path(profile['base_cv_variants'][variant])
    cv=source_cv.read_text(encoding='utf-8') if source_cv.exists() else ''
    matched_skills=[s for s in profile['skills'] if s.lower() in offer['description'].lower() or s.lower() in offer['title'].lower()]
    offer_tokens=tokenize(offer['description']+' '+offer['title'])
    cv_tokens=tokenize(cv)
    missing_keywords=[w for w in sorted(set(offer_tokens)-set(cv_tokens)) if len(w)>3][:20]
    strongest_keywords=[w for w in sorted(set(offer_tokens)) if w in cv_tokens and len(w)>3][:12]
    summary_lines=[]
    if matched_skills:
        summary_lines.append(f"Perfil orientado a {offer['title']} con experiencia relevante en {', '.join(matched_skills[:6])}.")
    else:
        summary_lines.append(f"Perfil orientado a {offer['title']} con foco en adaptación al stack y responsabilidades del puesto.")
    if profile.get('seniority'):
        summary_lines.append(f"Nivel declarado: {profile['seniority']}.")
    gap_lines=[]
    for kw in missing_keywords[:8]:
        gap_lines.append(f"- Revisar si puedes reflejar experiencia real con: {kw}")
    reordered_bullets=[]
    for skill in matched_skills[:8]:
        reordered_bullets.append(f"- Destacar experiencia comprobable en {skill}")
    if not reordered_bullets:
        reordered_bullets.append('- Reordenar experiencia y proyectos según las responsabilidades del puesto')
    tailored=f"# CV adaptado\n\n## Objetivo\nAplicación orientada a: {offer['title']} en {offer['company']}\n\n## Variante base usada\n{variant or 'general'}\n\n## Resumen profesional sugerido\n"+'\n'.join(f"- {x}" for x in summary_lines)+"\n\n## Skills a resaltar\n"+'\n'.join(f"- {s}" for s in matched_skills[:15])+"\n\n## Bullets / focos a priorizar\n"+'\n'.join(reordered_bullets)+"\n\n## Keywords ya cubiertas\n"+'\n'.join(f"- {k}" for k in strongest_keywords)+"\n\n## Posibles gaps o keywords faltantes\n"+'\n'.join(gap_lines)+f"\n\n## CV base\n\n{cv}\n"
    out=user_dir(args.user)/f'tailored-{args.offer_id}.md'; out.write_text(tailored, encoding='utf-8'); append_history(args.user,'tailor_cv',{'offer_id':args.offer_id,'file':str(out),'variant':variant or 'general'}); print(str(out))

def feedback(args):
    learning=get_learning(args.user); event={'ts':now_iso(),'offer_id':args.offer_id,'decision':args.decision,'reason':args.reason}; learning['history'].append(event); base_delta=0.08 if args.decision=='accepted' else -0.05; learning['weights']['role_match']=max(0.2, learning['weights']['role_match']+base_delta); learning['weights']['skill_match']=max(0.2, learning['weights']['skill_match']+base_delta); learning['weights']['keyword_match']=max(0.2, learning['weights']['keyword_match']+base_delta/2)
    if args.reason and args.reason in learning['reason_adjustments']:
        for key, delta in learning['reason_adjustments'][args.reason].items(): learning['weights'][key]=max(0.1, learning['weights'][key]+(delta if args.decision=='accepted' else -delta))
    update_user_state(args.user, learning_json=learning); conn=db_conn(); conn.execute('INSERT INTO applications (id,user_id,offer_id,queue_id,title,company,mode,status,notes,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex[:10],args.user,args.offer_id,None,None,None,'feedback',args.decision,args.reason or '',now_iso())); conn.commit(); conn.close(); append_history(args.user,'feedback',event); print('OK')

def assist_apply(args):
    item=next((i for i in get_review_queue(args.user) if i['queue_id']==args.queue_id), None); item or fail('Queue item not found'); conn=db_conn(); conn.execute('INSERT INTO applications (id,user_id,offer_id,queue_id,title,company,mode,status,notes,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex[:10],args.user,item['offer_id'],args.queue_id,item['title'],item['company'],'assisted',args.status,args.notes or '',now_iso()));
    if args.status in ('ready','sent'): conn.execute('UPDATE review_queue SET state=?, updated_at=? WHERE queue_id=? AND user_id=?',('applied',now_iso(),args.queue_id,args.user))
    conn.commit(); conn.close(); record={'ts':now_iso(),'queue_id':args.queue_id,'offer_id':item['offer_id'],'title':item['title'],'company':item['company'],'mode':'assisted','status':args.status,'notes':args.notes or ''}; append_history(args.user,'assist_apply',record); print(json.dumps(record, ensure_ascii=False, indent=2))

def record_outcome(args):
    offers={o['id']: o for o in get_offers(args.user)}
    offer=offers.get(args.offer_id)
    offer or fail('Offer not found')
    learning=get_learning(args.user)
    event={'ts':now_iso(),'offer_id':args.offer_id,'outcome':args.outcome,'source':offer.get('source'),'notes':args.notes or ''}
    learning.setdefault('real_outcomes', []).append(event)
    source_scores=learning.setdefault('source_scores', {})
    source=offer.get('source') or 'unknown'
    source_scores.setdefault(source, {'interview':0,'offer':0,'rejected_after_apply':0,'ignored':0})
    source_scores[source][args.outcome]=source_scores[source].get(args.outcome,0)+1
    if args.outcome=='interview':
        learning['weights']['role_match']=min(3.0, learning['weights']['role_match']+0.05)
        learning['weights']['skill_match']=min(3.0, learning['weights']['skill_match']+0.05)
    elif args.outcome=='offer':
        learning['weights']['role_match']=min(3.0, learning['weights']['role_match']+0.1)
        learning['weights']['skill_match']=min(3.0, learning['weights']['skill_match']+0.1)
        learning['weights']['keyword_match']=min(3.0, learning['weights']['keyword_match']+0.08)
    elif args.outcome=='rejected_after_apply':
        learning['weights']['keyword_match']=max(0.2, learning['weights']['keyword_match']-0.03)
    update_user_state(args.user, learning_json=learning)
    append_history(args.user,'record_outcome',event)
    print('OK')

def learning_report(args):
    learning=get_learning(args.user)
    print(json.dumps({'weights':learning.get('weights',{}),'source_scores':learning.get('source_scores',{}),'real_outcomes':learning.get('real_outcomes',[])}, ensure_ascii=False, indent=2))

def show_history(args): hist=get_history_obj(args.user)['events']; hist=hist[-args.limit:] if args.limit else hist; print(json.dumps({'events':hist}, ensure_ascii=False, indent=2))
def reset_learning(args): update_user_state(args.user, learning_json=DEFAULT_LEARNING); append_history(args.user,'reset_learning',{}); print('OK')
def backup_user_data(args): out=backup_user_data_inner(args.user); append_history(args.user,'backup_user_data',{'path':str(out)}); print(str(out))

def doctor(args):
    ensure_user(args.user); problems=[]
    try: init_db(); db_conn().close(); get_profile(args.user); get_learning(args.user); get_onboarding(args.user); get_templates(args.user); get_history_obj(args.user); get_sources(args.user)
    except Exception as e: problems.append(str(e))
    print(json.dumps({'ok': not problems, 'problems': problems}, ensure_ascii=False, indent=2))

def status(args): print(json.dumps({'profile':get_profile(args.user),'learning':get_learning(args.user),'offers':len(get_offers(args.user)),'applications':len(get_applications(args.user)),'review_queue':len(get_review_queue(args.user)),'sources':len(get_sources(args.user).get('sources',[])),'history_events':len(get_history_obj(args.user)['events']),'onboarding':get_onboarding(args.user),'db':str(DB_PATH)}, ensure_ascii=False, indent=2))
def init_app(args): init_db(); ensure_global_templates(); print(str(DB_PATH))

def main():
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest='cmd', required=True)
    p=sub.add_parser('init-app'); p=sub.add_parser('start-onboarding'); p.add_argument('--user', required=True); p=sub.add_parser('complete-onboarding'); p.add_argument('--user', required=True); p=sub.add_parser('list-users')
    p=sub.add_parser('set-profile'); p.add_argument('--user', required=True); p.add_argument('--name'); p.add_argument('--email'); p.add_argument('--roles', nargs='*'); p.add_argument('--skills', nargs='*'); p.add_argument('--seniority'); p.add_argument('--languages', nargs='*'); p.add_argument('--locations', nargs='*'); p.add_argument('--remote', choices=['true','false'])
    p=sub.add_parser('import-profile-json'); p.add_argument('--user', required=True); p.add_argument('--file', required=True)
    p=sub.add_parser('import-cv'); p.add_argument('--user', required=True); p.add_argument('--file', required=True)
    p=sub.add_parser('prefill-from-cv'); p.add_argument('--user', required=True); p.add_argument('--file', required=True)
    p=sub.add_parser('save-cv-variant'); p.add_argument('--user', required=True); p.add_argument('--variant', required=True); p.add_argument('--file', required=True)
    p=sub.add_parser('list-templates'); p.add_argument('--user', required=True)
    p=sub.add_parser('set-template'); p.add_argument('--user', required=True); p.add_argument('--name', required=True); p.add_argument('--file'); p.add_argument('--content')
    p=sub.add_parser('generate-message'); p.add_argument('--user', required=True); p.add_argument('--offer-id', required=True); p.add_argument('--template', required=True)
    p=sub.add_parser('add-offer'); p.add_argument('--user', required=True); p.add_argument('--title', required=True); p.add_argument('--company', required=True); p.add_argument('--url', default=''); p.add_argument('--description', required=True); p.add_argument('--location'); p.add_argument('--remote', choices=['true','false']); p.add_argument('--salary'); p.add_argument('--languages', nargs='*'); p.add_argument('--source')
    p=sub.add_parser('add-source'); p.add_argument('--user', required=True); p.add_argument('--kind', choices=['rss','web'], required=True); p.add_argument('--url', required=True); p.add_argument('--label')
    p=sub.add_parser('ingest-sources'); p.add_argument('--user', required=True)
    p=sub.add_parser('rank-offers'); p.add_argument('--user', required=True)
    p=sub.add_parser('build-review-queue'); p.add_argument('--user', required=True); p.add_argument('--limit', type=int, default=10)
    p=sub.add_parser('review-queue'); p.add_argument('--user', required=True)
    p=sub.add_parser('update-review'); p.add_argument('--user', required=True); p.add_argument('--queue-id', required=True); p.add_argument('--state', choices=REVIEW_STATES, required=True)
    p=sub.add_parser('tailor-cv'); p.add_argument('--user', required=True); p.add_argument('--offer-id', required=True); p.add_argument('--variant')
    p=sub.add_parser('feedback'); p.add_argument('--user', required=True); p.add_argument('--offer-id', required=True); p.add_argument('--decision', choices=['accepted','rejected'], required=True); p.add_argument('--reason', choices=VALID_REASONS)
    p=sub.add_parser('assist-apply'); p.add_argument('--user', required=True); p.add_argument('--queue-id', required=True); p.add_argument('--status', choices=ASSIST_STATES, required=True); p.add_argument('--notes')
    p=sub.add_parser('record-outcome'); p.add_argument('--user', required=True); p.add_argument('--offer-id', required=True); p.add_argument('--outcome', choices=REAL_OUTCOMES, required=True); p.add_argument('--notes')
    p=sub.add_parser('learning-report'); p.add_argument('--user', required=True)
    p=sub.add_parser('show-history'); p.add_argument('--user', required=True); p.add_argument('--limit', type=int)
    p=sub.add_parser('reset-learning'); p.add_argument('--user', required=True)
    p=sub.add_parser('reset-user'); p.add_argument('--user', required=True)
    p=sub.add_parser('backup-user-data'); p.add_argument('--user', required=True)
    p=sub.add_parser('doctor'); p.add_argument('--user', required=True)
    p=sub.add_parser('status'); p.add_argument('--user', required=True)
    args=ap.parse_args(); {'init-app':init_app,'start-onboarding':start_onboarding,'complete-onboarding':complete_onboarding,'list-users':list_users,'prefill-from-cv':prefill_from_cv,'set-profile':set_profile,'import-profile-json':import_profile_json,'import-cv':import_cv,'save-cv-variant':save_cv_variant,'list-templates':list_templates,'set-template':set_template,'generate-message':generate_message,'add-offer':add_offer,'add-source':add_source,'ingest-sources':ingest_sources,'rank-offers':rank_offers,'build-review-queue':build_review_queue,'review-queue':review_queue,'update-review':update_review,'tailor-cv':tailor_cv,'feedback':feedback,'assist-apply':assist_apply,'record-outcome':record_outcome,'learning-report':learning_report,'show-history':show_history,'reset-learning':reset_learning,'reset-user':reset_user,'backup-user-data':backup_user_data,'doctor':doctor,'status':status}[args.cmd](args)

if __name__=='__main__': main()
