import hashlib,json,os,re,subprocess,threading,time,urllib.request,urllib.error
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urljoin
PORT=int(os.environ.get('PORT','10000'))
CID=os.environ.get('GOFILE_CONTENT_ID','RxSFAJll')
PING=int(os.environ.get('SELF_PING_INTERVAL_SECONDS','600'))
GAP=int(os.environ.get('GOFILE_INTERVAL_DAYS','9'))*86400
RETRY=int(os.environ.get('GOFILE_RETRY_SECONDS','600'))
WANT=int(os.environ.get('DOWNLOAD_MIB','10'))*1024*1024
BASE=(os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL') or '').rstrip('/')
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36'
T0=time.time()
def now(): return datetime.now(timezone.utc).isoformat()
def nodev():
 try: return subprocess.check_output(['node','--version'],text=True,timeout=5).strip()
 except Exception as e: return 'unavailable: '+str(e)
S={'status':'ok','service':'keepalive-gofile-bartz','gofile_content_id':CID,'started_at':now(),'last_success':None,'last_attempt':None,'last_error':None,'last_download_bytes':0,'gofile_attempts':0,'gofile_successes':0,'self_pings':0,'last_self_ping':None,'last_self_ping_error':None,'self_ping_interval_seconds':PING,'gofile_interval_days':GAP//86400,'download_mib':WANT//1048576,'public_url':BASE or None,'node':nodev()}
L=threading.Lock()
def snap():
 with L: d=dict(S)
 d['uptime_seconds']=int(time.time()-T0); return d
def req(url,headers=None,data=None,timeout=60):
 h={'User-Agent':UA,'Accept':'*/*','Accept-Language':'en-US'}
 if headers: h.update(headers)
 return urllib.request.urlopen(urllib.request.Request(url,headers=h,data=data),timeout=timeout)
def text(url):
 with req(url,timeout=15) as r: return r.read(4000000).decode('utf-8','ignore')
def token():
 p={'data':{'token':os.environ.get('GOFILE_TOKEN')}} if os.environ.get('GOFILE_TOKEN') else json.loads(req('https://api.gofile.io/accounts',{'Content-Type':'application/json','X-BL':'en-US'},b'{}',15).read().decode())
 t=(p.get('data') or {}).get('token')
 if not t: raise RuntimeError('guest sem token: '+str(p)[:300])
 return t
def wts(tok):
 out=[]
 try: obf=text('https://gofile.io/js/wt.obf.js')
 except Exception: obf=''
 pre="Object.defineProperty(globalThis,'navigator',{value:{userAgent:'"+UA+"',language:'en-US',languages:['en-US']}});globalThis.window=globalThis;globalThis.document={};Object.defineProperty(globalThis,'localStorage',{value:{getItem:k=>k=='accountToken'?'"+tok+"':null,setItem:()=>{},removeItem:()=>{}}});"
 run=pre+obf+';(async()=>{console.log(await generateWT(process.argv[1]))})()'
 try: out.append(subprocess.check_output(['node','-e',run,tok],text=True,timeout=15).strip())
 except Exception: pass
 win=int(time.time())//14400
 for salt in []:
  out.append(hashlib.sha256((UA+'::en-US::'+tok+'::'+str(win)+'::'+salt).encode()).hexdigest())
 return [x for x in dict.fromkeys(out) if x]
def find(d):
 if not isinstance(d,dict): return None
 if d.get('link'): return d['link']
 c=d.get('children') or {}
 if isinstance(c,dict): c=list(c.values())
 for x in c:
  y=find(x)
  if y: return y
 return None
def link(tok):
 errs=[]
 for wt in dict.fromkeys(wts(tok)+[None]):
  u='https://api.gofile.io/contents/'+CID
  h={'Authorization':'Bearer '+tok,'X-Account-Token':tok,'X-Website-Token':wt or '','X-BL':'en-US','Cookie':'accountToken='+tok,'Origin':'https://gofile.io','Referer':'https://gofile.io/d/'+CID}
  try:
   with req(u,h,timeout=15) as r: p=json.loads(r.read().decode())
  except urllib.error.HTTPError as e:
   errs.append('wt='+str(wt)[:12]+' HTTP '+str(e.code)+' '+e.read(250).decode('utf-8','ignore')); continue
  except Exception as e:
   errs.append('wt='+str(wt)[:12]+' '+str(e)); continue
  y=find(p.get('data') or {})
  if y: return y
  errs.append('wt='+str(wt)[:12]+' '+str(p)[:250])
 raise RuntimeError(' ; '.join(errs)[:900])
def partial(url,tok):
 h={'Cookie':'accountToken='+tok,'Referer':'https://gofile.io/d/'+CID,'Range':'bytes=0-'+str(WANT-1)}
 total=0
 with req(url,h,timeout=60) as r:
  if r.status not in (200,206): raise RuntimeError('download HTTP '+str(r.status))
  while total<WANT:
   chunk=r.read(min(262144,WANT-total))
   if not chunk: break
   total+=len(chunk)
 if total<=0: raise RuntimeError('download 0 bytes')
 return total
def gofile_once():
 with L: S['gofile_attempts']+=1; S['last_attempt']=now(); S['last_error']=None; S['stage']='start'
 S['stage']='token'; tok=token(); S['stage']='link'; y=link(tok); S['stage']='download'; total=partial(y,tok); S['stage']='done'
 with L: S['gofile_successes']+=1; S['last_success']=now(); S['last_download_bytes']=total; S['last_error']=None
 print('[gofile] sucesso bytes='+str(total),flush=True)
def gofile_loop():
 time.sleep(3)
 while True:
  try: gofile_once(); time.sleep(GAP)
  except Exception as e:
   with L: S['last_error']=str(e)[:900]
   print('[gofile] erro '+str(e),flush=True); time.sleep(RETRY)
def ping_loop():
 time.sleep(20)
 while True:
  base=BASE or 'http://127.0.0.1:'+str(PORT)
  try:
   with req(base+'/health',{'X-Self-Ping':'1'},timeout=60) as r:
    r.read()
    if r.status!=200: raise RuntimeError('HTTP '+str(r.status))
   with L: S['self_pings']+=1; S['last_self_ping']=now(); S['last_self_ping_error']=None
   print('[self-ping] ok '+str(S['self_pings']),flush=True)
  except Exception as e:
   with L: S['last_self_ping_error']=str(e)[:300]
   print('[self-ping] erro '+str(e),flush=True)
  time.sleep(PING)
class H(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path.split('?')[0] in ('/','/health','/healthz'):
   b=json.dumps(snap(),indent=2).encode(); self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
  else: self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
 def log_message(self,fmt,*a): print('[http] '+fmt%a,flush=True)
if __name__=='__main__':
 threading.Thread(target=gofile_loop,daemon=True).start(); threading.Thread(target=ping_loop,daemon=True).start()
 print('[boot] porta '+str(PORT)+' base='+(BASE or '-')+' node='+S['node'],flush=True)
 ThreadingHTTPServer(('0.0.0.0',PORT),H).serve_forever()
