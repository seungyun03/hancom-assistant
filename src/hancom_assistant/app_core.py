"""Local-only model, retrieval, user profile, validation and document services."""
import datetime as dt
import hashlib,json,os,re,shutil,subprocess,threading,time,sys
from pathlib import Path
from decimal import Decimal,InvalidOperation
import numpy as np
import requests
from project_paths import ROOT
DATA=ROOT/'user_data';DATA.mkdir(exist_ok=True)
LIB=ROOT/'data/library'
MODEL='exaone3.5:7.8b';EMBED='embeddinggemma'
LOCAL_HOST='127.0.0.1:11439'
LOCAL_URL='http://'+LOCAL_HOST

def starter_suggestion(prefix,field,profile):
    compact=lambda s:re.sub(r'\s+','',s).rstrip(':：')
    label_only=bool(field) and compact(prefix)==compact(field)
    if prefix.strip() and not label_only:return None
    from hwpx_preserve import profile_field
    key=profile_field(field,profile)
    value=profile.get(key,'') if key else ''
    if key=='작성일':value=dt.date.today().isoformat()
    if not value:return None
    return ('\r\n' if label_only else '')+value

def read_json(path,default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def save_json(path,value):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,path)

class Profile:
    def __init__(self,path=None):self.path=path or DATA/'profile.dpapi'
    def load(self):
        if not self.path.exists():return {}
        import win32crypt
        return json.loads(win32crypt.CryptUnprotectData(self.path.read_bytes(),None,None,None,0)[1].decode())
    def save(self,value):
        import win32crypt
        raw=win32crypt.CryptProtectData(json.dumps(value,ensure_ascii=False).encode(),'HWP assistant profile',None,None,None,0)
        temp=self.path.with_suffix('.tmp');temp.write_bytes(raw);os.replace(temp,self.path)

def reserve_copy(source,directory,name):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',name).rstrip(' .') or '새 문서'
    name=name[:180].rstrip(' .')
    if re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',name):name='_'+name
    for n in range(100000):
        target=directory/(name+(f' ({n})' if n else '')+'.hwpx')
        try:dest=target.open('xb')
        except FileExistsError:continue
        try:
            with dest,Path(source).open('rb') as src:shutil.copyfileobj(src,dest)
            return target
        except Exception:
            target.unlink(missing_ok=True)
            raise
    raise RuntimeError('파일명 중복이 너무 많습니다.')

def money(text):
    text=str(text).strip().replace(',','').replace(' ','').replace('₩','')
    match=re.fullmatch(r'(\d+(?:\.\d+)?)(만|천|억)?원?',text)
    if not match:raise ValueError('금액 형식')
    return Decimal(match[1])*{'만':10000,'천':1000,'억':100000000,None:1}[match[2]]

def date_value(text):
    parts=re.findall(r'\d+',text)
    if len(parts)!=3:raise ValueError('날짜 형식')
    return dt.date(*map(int,parts))

def validate(values,rules,required=False):
    issues=[]
    def issue(field,reason,severity='error'):
        issues.append({'field':field,'text':values.get(field,''),'reason':reason,'severity':severity})
    for field,text in values.items():
        if not str(text).strip():continue
        from form_schema import field_spec,validate_value
        spec=field_spec(field)
        if spec:
            reason,severity=validate_value(str(text),spec)
            if reason:issue(field,reason,severity)
    for rule in rules:
        field=rule['field'];text=values.get(field,'')
        try:
            if rule['type']=='max_field' and text and values.get(rule['limit_field']):
                limit=money(values[rule['limit_field']]);amount=money(text)
                if amount>limit:issue(field,f"입력된 {rule['limit_field']} {limit:,.0f}원을 {amount-limit:,.0f}원 초과했습니다. 근거: {rule.get('source','서식 설정')}")
            elif rule['type']=='date_order' and text and values.get(rule['start_field']):
                if date_value(text)<date_value(values[rule['start_field']]):issue(field,'종료일은 시작일보다 빠를 수 없습니다.')
            elif rule['type']=='required' and required and not text.strip():issue(field,'필수 항목을 작성하세요.')
        except (ValueError,InvalidOperation):pass
    return issues

def ensure_runtime():
    session=requests.Session();session.trust_env=False
    try:session.get(LOCAL_URL+'/api/version',timeout=1).raise_for_status();return
    except requests.RequestException:pass
    exe=ROOT/'runtime/ollama/ollama.exe'
    if not exe.exists():raise RuntimeError('로컬 모델 설치가 필요합니다. scripts/setup_local_runtime.py를 실행하세요.')
    env=os.environ.copy();env.update(OLLAMA_HOST=LOCAL_HOST,OLLAMA_NO_CLOUD='1',OLLAMA_MODELS=str(ROOT/'runtime/models'),OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='2')
    with (ROOT/'runtime/server.log').open('ab') as log:
        # A frozen app's DLL search directory is inherited by external programs.
        # Do not let a persistent model runner hold the one-file host's temporary DLLs.
        frozen_directory=getattr(sys,'_MEIPASS',None)
        if frozen_directory:
            import ctypes
            env['PATH']=os.pathsep.join(p for p in env.get('PATH','').split(os.pathsep)
                                      if not p.lower().startswith(str(frozen_directory).lower()))
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            subprocess.Popen([str(exe),'serve'],stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                             env=env,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
        finally:
            if frozen_directory:
                ctypes.windll.kernel32.SetDllDirectoryW(ctypes.c_wchar_p(frozen_directory))
    for _ in range(20):
        try:session.get(LOCAL_URL+'/api/version',timeout=1).raise_for_status();return
        except requests.RequestException:time.sleep(.5)
    raise RuntimeError('로컬 모델 실행기가 응답하지 않습니다.')

class Engine:
    def __init__(self):
        self.catalog=read_json(LIB/'catalog.json',[])+read_json(DATA/'custom_catalog.json',[])
        self.corpus=read_json(LIB/'corpus.json',[])
        self.lock=threading.Lock();self.query_cache={}
        self.vectors={}
        for kind,items in [('templates',self.catalog),('corpus',self.corpus)]:
            path=LIB/(kind+'_vectors.npz')
            if path.exists():
                a=np.load(path,allow_pickle=False)
                if list(a['ids'])==[x['id'] for x in items]:self.vectors[kind]=a['vectors']

    def post(self,endpoint,payload,timeout=60):
        s=requests.Session();s.trust_env=False
        # No configurable remote URLs, remote models or redirects.
        if payload.get('model') not in (MODEL,EMBED):raise ValueError('허용되지 않은 로컬 모델')
        try:r=s.post(LOCAL_URL+'/api/'+endpoint,json=payload,timeout=(3,timeout),allow_redirects=False)
        except requests.ConnectionError:
            ensure_runtime()
            r=s.post(LOCAL_URL+'/api/'+endpoint,json=payload,timeout=(3,timeout),allow_redirects=False)
        if r.status_code!=200:raise RuntimeError('로컬 모델 요청 실패: '+str(r.status_code))
        result=r.json()
        if 'error' in result:raise RuntimeError(result['error'])
        return result

    def embed(self,texts):
        a=np.array(self.post('embed',{'model':EMBED,'input':texts,'keep_alive':'10m'},120)['embeddings'],dtype=np.float32)
        return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-9)

    def build_index(self):
        for kind,items in [('templates',self.catalog),('corpus',self.corpus)]:
            if kind in self.vectors:continue
            rows=[]
            for i in range(0,len(items),24):
                group=items[i:i+24]
                texts=[x.get('search_text',x.get('title','')+' '+x.get('text',''))[:3000] for x in group]
                rows.append(self.embed(texts))
                print(kind,min(i+24,len(items)),len(items),flush=True)
            if rows:
                vectors=np.vstack(rows);self.vectors[kind]=vectors
                np.savez_compressed(LIB/(kind+'_vectors.npz'),ids=np.array([x['id'] for x in items]),vectors=vectors)

    def search(self,query,kind='templates',limit=10):
        if kind=='templates':
            from template_search import TemplateSearch
            with self.lock:
                if not hasattr(self,'template_search'):self.template_search=TemplateSearch(self)
            return self.template_search.search(query,limit)
        items=self.catalog if kind=='templates' else self.corpus
        if not query.strip():return [(0.,x) for x in items[:limit]]
        if kind not in self.vectors:
            raise RuntimeError('검색 인덱스 준비가 필요합니다. scripts/build_local_index.py를 실행하세요.')
        with self.lock:
            vector=self.query_cache.get(query)
            if vector is None:
                vector=self.embed([query])[0]
                if len(self.query_cache)>100:self.query_cache.clear()
                self.query_cache[query]=vector
        scores=self.vectors[kind]@vector
        return [(float(scores[i]),items[i]) for i in np.argsort(-scores)[:limit] if scores[i]>.2]

    def complete(self,prefix,field='',template='',facts=None):
        from form_schema import field_spec
        spec=field_spec(field)
        if not spec or spec['kind']!='narrative':return '',[]
        from grounded_completion import complete_from_examples
        result=complete_from_examples(prefix,field,template,facts,
            read_json(DATA/'completion_examples.json',[]))
        if result[0]:return result
        from draft_completion import draft_completion
        from source_context import original_context
        # The original texts are usable context without manual example registration.
        refs=original_context(self,prefix,field,template)
        return draft_completion(self,prefix,field,template,facts or {},refs)


def fill_document(path,profile):
    """Only fill explicitly named fields. Never infer a person's role from a nearby label."""
    import pythoncom,win32com.client
    pythoncom.CoInitialize();h=None
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject')
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        if not h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule'):raise RuntimeError('한글 파일 접근 모듈을 확인하세요.')
        if not h.Open(str(Path(path).resolve()),'HWPX',''):raise RuntimeError('한글 문서를 열지 못했습니다.')
        fields=set(h.GetFieldList(0,0).split('\x02'))
        values={k:profile.get(k,'') for k in ['이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편']}
        values['작성일']=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
        for k,v in values.items():
            if k in fields and v and not h.GetFieldText(k).strip():h.PutFieldText(k,v)
        signature=profile.get('서명파일','')
        if '서명' in fields and signature and Path(signature).is_file():
            if h.MoveToField('서명',True,True,False):h.InsertPicture(str(Path(signature).resolve()),True,1,False,False,0,25,12)
        if not h.SaveAs(str(Path(path).resolve()),'HWPX',''):raise RuntimeError('문서 저장에 실패했습니다.')
        return fields
    finally:
        try:
            if h is not None:
                try:h.Clear(1)
                finally:h.Quit()
        finally:pythoncom.CoUninitialize()
