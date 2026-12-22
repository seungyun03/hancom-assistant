"""Small desktop workflow: search, create, profile and field-aware checks."""
import json,os,queue,threading,time
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from app_core import ROOT,DATA,Engine,Profile,reserve_copy,save_json,read_json,validate
from field_tooltip import FieldTooltip
from hwpx_preserve import inspect_document,apply_text_plan,automatic_profile_plan
from live_validation import LiveValidator,cached_cell_label,fill_empty_profile_cells

class Workspace:
    def __init__(self,parent,app):
        self.app=app;self.engine=Engine();self.store=Profile();self.profile=self.store.load()
        self.events=queue.Queue();self.search_version=0;self.pending=None;self.results=[];self.active=None
        self.search_lock=threading.Lock();self.search_request=None;self.search_active=False
        self.results_version=-1
        self.creating=False;self.indexing=False
        self.field_draft_busy=False
        self.text_plans=read_json(DATA/'template_text_plans.json',{})
        from semantic_validation import SemanticReviewer
        from relevance import RelevanceScorer
        from sentence_review import FlowReviewer
        self.live_validator=LiveValidator(Profile(DATA/'live_colors.dpapi'),SemanticReviewer(self.engine),RelevanceScorer(self.engine),FlowReviewer(self.engine))
        self.created=read_json(DATA/'documents.json',{})
        self.validation_token=None
        self.original_colors={tuple(x['key']):x['color'] for x in read_json(DATA/'field_colors.json',[])}
        self.current_issues=[]
        self.tooltip=FieldTooltip(app.root)
        tabs=ttk.Notebook(parent);tabs.pack(fill='both',expand=True,pady=(0,8))
        search=ttk.Frame(tabs,padding=10);settings_tab=ttk.Frame(tabs,padding=10);checks=ttk.Frame(tabs,padding=10)
        canvas=tk.Canvas(settings_tab,bg='#f4faff',highlightthickness=0,height=350)
        scroll=ttk.Scrollbar(settings_tab,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        settings=ttk.Frame(canvas);settings_id=canvas.create_window((0,0),window=settings,anchor='nw')
        settings.bind('<Configure>',lambda _:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda event:canvas.itemconfigure(settings_id,width=event.width))
        tabs.add(search,text='서식');tabs.add(checks,text='검사');tabs.add(settings_tab,text='내 정보')
        search.columnconfigure(0,weight=1);search.rowconfigure(1,weight=1)
        checks.columnconfigure(0,weight=1);checks.rowconfigure(0,weight=1)
        self.query=tk.StringVar()
        search_bar=ttk.Frame(search);search_bar.grid(row=0,column=0,sticky='ew',pady=(0,8))
        ttk.Label(search_bar,text='검색').pack(side='left',padx=(0,8))
        self.search_status=tk.StringVar(value='')
        ttk.Label(search_bar,textvariable=self.search_status).pack(side='right',padx=(8,0))
        entry=ttk.Entry(search_bar,textvariable=self.query,font=('맑은 고딕',12));entry.pack(side='left',fill='x',expand=True)
        self.list=tk.Listbox(search,height=8,font=('맑은 고딕',11),activestyle='dotbox',exportselection=False)
        self.list.grid(row=1,column=0,sticky='nsew')
        self.detail=tk.StringVar(value='')
        buttons=ttk.Frame(search);buttons.grid(row=2,column=0,sticky='ew',pady=(8,0))
        self.create_button=ttk.Button(buttons,text='문서 생성',command=self.create)
        self.create_button.pack(side='left')
        ttk.Button(buttons,text='입력칸 설정',command=self.configure_fields).pack(side='left',padx=5)
        ttk.Button(buttons,text='원본 정보',command=self.show_source).pack(side='left')
        ttk.Button(buttons,text='서식 추가',command=self.import_template).pack(side='right')
        ttk.Button(search,text='작성 사례 등록',command=self.register_example).grid(row=3,column=0,sticky='w',pady=(8,0))
        self.list.bind('<<ListboxSelect>>',self.describe);self.list.bind('<Double-Button-1>',lambda e:self.create())
        self.list.bind('<Return>',lambda e:self.create());entry.bind('<Return>',lambda e:self.create())
        entry.bind('<Down>',lambda e:self.focus_list())
        self.query.trace_add('write',self.schedule_search)
        self.profile_vars={}
        departments=sorted((set(x.get('department','') for x in self.engine.catalog)|{'기술개발과','기술혁신정책과','행정지원과','기타',self.profile.get('부서','')})-{''})
        for i,label in enumerate(['이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편','서명파일','저장폴더']):
            ttk.Label(settings,text=label).grid(row=i,column=0,sticky='w',pady=4)
            value=self.profile.get(label,str(ROOT/'output') if label=='저장폴더' else '')
            var=tk.StringVar(value=value);self.profile_vars[label]=var
            if label=='부서':widget=ttk.Combobox(settings,textvariable=var,values=departments,state='readonly')
            else:widget=ttk.Entry(settings,textvariable=var,width=38)
            widget.grid(row=i,column=1,sticky='ew',padx=8)
            if label in ('서명파일','저장폴더'):
                ttk.Button(settings,text='선택',command=lambda k=label:self.pick(k)).grid(row=i,column=2)
        settings.columnconfigure(1,weight=1)
        ttk.Button(settings,text='내 정보 저장',command=self.save_profile).grid(row=11,column=1,sticky='w',pady=8)
        self.issues=tk.Listbox(checks,height=7,font=('맑은 고딕',10));self.issues.grid(row=0,column=0,sticky='nsew')
        self.reason=tk.StringVar(value='검사 대기')
        ttk.Label(checks,textvariable=self.reason,wraplength=510).grid(row=1,column=0,sticky='w',pady=6)
        self.issues.bind('<<ListboxSelect>>',self.explain)
        check_buttons=ttk.Frame(checks);check_buttons.grid(row=2,column=0,sticky='ew')
        ttk.Button(check_buttons,text='전체 검사',command=self.begin_document_check).pack(side='left')
        ttk.Button(check_buttons,text='오류 이동',command=self.goto_issue).pack(side='left',padx=8)
        ttk.Button(check_buttons,text='정보 적용',command=self.apply_profile_active).pack(side='right')
        self.app.root.after(100,self.poll)
        self.schedule_search()
        if not self.profile.get('이름'):tabs.select(settings_tab)

    def focus_list(self):
        if self.list.size():self.list.focus_set();self.list.selection_set(0)
        return 'break'

    def request_full_draft(self):
        if self.field_draft_busy:return
        if not self.app.hwp:self.app.status.set('한글 연결 필요');return
        from field_draft import capture_field,generate_field
        try:
            captured=capture_field(self.app.hwp);ctx=self.context(include_document=True)
        except Exception as exc:self.app.status.set(str(exc));return
        self.field_draft_busy=True;self.app.reset()
        self.app.status.set('초안 작성 중')
        def worker():
            try:
                text,refs,note=generate_field(self.engine,captured,ctx['template'],ctx['facts'])
                self.events.put(('field_draft',None,(captured,text,refs,note)))
            except Exception as exc:self.events.put(('field_draft_error',None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()

    def preview_full_draft(self,payload):
        captured,text,refs,note=payload
        window=tk.Toplevel(self.app.root);window.title(captured['label']+' · 전체 초안');window.geometry('680x460')
        ttk.Label(window,text=note,padding=12,wraplength=640).pack(anchor='w')
        editor=tk.Text(window,wrap='word',font=('맑은 고딕',12));editor.pack(fill='both',expand=True,padx=12);editor.insert('1.0',text)
        if refs:ttk.Label(window,text='참고 원문: '+refs[0]['title'],wraplength=640,padding=8).pack(anchor='w')
        row=ttk.Frame(window,padding=12);row.pack(fill='x')
        def apply():
            from field_draft import apply_field
            try:apply_field(self.app.hwp,captured,editor.get('1.0','end').strip())
            except Exception as exc:messagebox.showerror('초안 적용',str(exc));return
            self.app.reset();self.app.status.set('초안 적용 완료');window.destroy()
        ttk.Button(row,text='현재 칸 교체',command=apply).pack(side='right')
        ttk.Button(row,text='취소',command=window.destroy).pack(side='right',padx=8)

    def pick(self,key):
        path=filedialog.askdirectory() if key=='저장폴더' else filedialog.askopenfilename(filetypes=[('서명 이미지','*.png *.jpg *.jpeg')])
        if path:self.profile_vars[key].set(path)

    def save_profile(self):
        value={k:v.get().strip() for k,v in self.profile_vars.items()}
        if not any(value.get(k) for k in ('이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편')):
            messagebox.showerror('내 정보','자동입력할 정보를 한 가지 이상 입력하세요.');return
        errors=[x for x in validate({k:value.get(k,'') for k in ('이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편')},[]) if x['severity']=='error']
        if errors:
            messagebox.showerror('내 정보',errors[0]['field']+': '+errors[0]['reason']);return
        if value.get('서명파일') and not Path(value['서명파일']).is_file():
            messagebox.showerror('내 정보','서명 이미지 파일을 찾을 수 없습니다. 파일을 다시 선택하세요.');return
        try:self.store.save(value)
        except Exception as exc:messagebox.showerror('저장 실패',str(exc));return
        self.profile=value;self.app.status.set('정보 저장 완료')
        if self.app.hwp:self.apply_profile_active()

    def schedule_search(self,*_):
        self.search_version+=1
        self.search_status.set('검색 중');self.create_button.state(['disabled'])
        self.results=[];self.results_version=-1;self.list.delete(0,'end')
        if self.pending:self.app.root.after_cancel(self.pending)
        self.pending=self.app.root.after(300,self.search)

    def search(self):
        self.pending=None;version=self.search_version;query=self.query.get()
        with self.search_lock:
            self.search_request=(version,query)
            if self.search_active:return
            self.search_active=True
        def worker():
            while True:
                with self.search_lock:
                    request=self.search_request;self.search_request=None
                    if request is None:self.search_active=False;return
                current_version,current_query=request
                try:self.events.put(('search',current_version,self.engine.search(current_query)))
                except Exception as e:self.events.put(('error',current_version,str(e)))
        threading.Thread(target=worker,daemon=True).start()

    def describe(self,*_):
        selected=self.list.curselection()
        if selected:
            item=self.results[selected[0]][1]
            kind={'managed':'앱 기본 서식 · 공식 기관 서식 아님','public':'공개 기관 서식 · 원본 서식 유지','custom':'사용자가 등록한 서식'}[item['kind']]
            self.detail.set(kind+'\n'+item.get('description','')[:180])

    def configure_fields(self):
        selected=self.list.curselection()
        if not selected:return
        item=self.results[selected[0]][1]
        try:info=inspect_document(ROOT/item['path'])
        except Exception as exc:messagebox.showerror('입력칸 설정',str(exc));return
        previous=self.text_plans.get(item['id'],{})
        actions=dict(previous.get('actions',{})) if previous.get('sha256')==info['sha256'] else {}
        window=tk.Toplevel(self.app.root);window.title('원본 입력칸 설정 — '+item['name']);window.geometry('880x560')
        ttk.Label(window,text='지울 작성 내용이나 자동입력할 칸만 선택하세요. 제목·항목명·안내문은 유지하세요.\n설정하지 않은 칸과 원본 파일은 변경하지 않습니다.',padding=10).pack(anchor='w')
        area=ttk.Frame(window);area.pack(fill='both',expand=True,padx=10)
        tree=ttk.Treeview(area,columns=('where','text','action'),show='headings',selectmode='extended')
        for key,title,width in [('where','원본 위치',210),('text','현재 텍스트',450),('action','생성 시 작업',120)]:
            tree.heading(key,text=title);tree.column(key,width=width)
        scroll=ttk.Scrollbar(area,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        groups={g['id']:g for g in info['groups']}
        for g in info['groups']:
            tree.insert('', 'end', iid=g['id'],values=(g['section'].split('/')[-1]+' / '+g['location'],g['text'][:250] or '(빈칸)',actions.get(g['id'],'유지') if g['editable'] else '개체 포함 · 유지'))
        row=ttk.Frame(window,padding=10);row.pack(fill='x')
        action=tk.StringVar(value='유지')
        ttk.Combobox(row,textvariable=action,values=['유지','비우기','이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편','작성일'],state='readonly',width=16).pack(side='left')
        def set_action():
            for key in tree.selection():
                if not groups[key]['editable']:continue
                if action.get()=='유지':actions.pop(key,None)
                else:actions[key]=action.get()
                tree.set(key,'action',action.get())
        ttk.Button(row,text='선택한 칸에 적용',command=set_action).pack(side='left',padx=6)
        def save():
            self.text_plans[item['id']]={'sha256':info['sha256'],'actions':actions}
            save_json(DATA/'template_text_plans.json',self.text_plans)
            self.app.status.set(f'입력칸 {len(actions)}개 설정을 저장했습니다. 새 문서 생성부터 적용됩니다.');window.destroy()
        ttk.Button(row,text='설정 저장',command=save).pack(side='right')
        source=ttk.Frame(window,padding=10);source.pack(fill='x')
        ttk.Label(source,text='원본: '+str((ROOT/item['path']).resolve()),wraplength=820).pack(anchor='w')

    def show_source(self):
        selected=self.list.curselection()
        if not selected:return
        item=self.results[selected[0]][1]
        messagebox.showinfo('원본 정보',item['name']+'\n\n파일: '+str((ROOT/item['path']).resolve())+'\n\n출처: '+(item.get('source_url') or '사용자 등록 파일'))

    def register_example(self):
        selected=self.list.curselection()
        if not selected:return
        template=self.results[selected[0]][1]
        path=filedialog.askopenfilename(title='실제 작성이 완료된 HWPX 선택',filetypes=[('한글 문서','*.hwpx')])
        if not path:return
        try:info=inspect_document(path)
        except Exception as exc:messagebox.showerror('작성 사례',str(exc));return
        window=tk.Toplevel(self.app.root);window.title('작성 사례 검토');window.geometry('740x600')
        ttk.Label(window,text='서식: '+template['name']+'\n공고·안내문·빈 서식은 작성 답변으로 등록하지 마세요.',padding=10).pack(anchor='w')
        field=tk.StringVar(value='신청사유')
        ttk.Label(window,text='항목명 (원본 칸의 항목명과 동일하게 입력)').pack(anchor='w',padx=10)
        ttk.Entry(window,textvariable=field).pack(fill='x',padx=10)
        groups=[g for g in info['groups'] if g['text'].strip()]
        listing=tk.Listbox(window,height=8);listing.pack(fill='both',expand=True,padx=10,pady=8)
        for g in groups:listing.insert('end',g['location']+' | '+g['text'][:100])
        ttk.Label(window,text='추천에 사용할 답변: 항목명·개인정보·특정 사건의 수치나 사실은 제거하세요.').pack(anchor='w',padx=10)
        editor=tk.Text(window,height=6,wrap='word');editor.pack(fill='x',padx=10)
        def select(_):
            if listing.curselection():
                editor.delete('1.0','end');editor.insert('1.0',groups[listing.curselection()[0]]['text'])
        listing.bind('<<ListboxSelect>>',select)
        approved=tk.BooleanVar(value=False)
        ttk.Checkbutton(window,text='실제 작성 답변이며 다른 문서에도 재사용할 수 있는 표현임을 확인했습니다.',variable=approved).pack(anchor='w',padx=10,pady=8)
        def save():
            import uuid
            text=editor.get('1.0','end').strip()
            if not approved.get() or not listing.curselection() or not field.get().strip() or not text:
                messagebox.showerror('작성 사례','원문과 항목을 선택하고 답변의 재사용 가능 여부를 확인하세요.');return
            if len(text)>1000:messagebox.showerror('작성 사례','답변은 1,000자 이하로 나누어 등록하세요.');return
            entries=read_json(DATA/'completion_examples.json',[])
            entries.append({'id':uuid.uuid4().hex,'template':template['name'],'field':field.get().strip(),
                'text':text,'approved':True,'reusable_without_case_facts':True,'source_file':str(Path(path).resolve()),
                'source_sha256':info['sha256'],'source_group':groups[listing.curselection()[0]]['id'],'source_title':Path(path).name})
            save_json(DATA/'completion_examples.json',entries)
            self.app.status.set('확인한 작성 사례를 로컬에 등록했습니다.');window.destroy()
        ttk.Button(window,text='검토한 답변 등록',command=save).pack(pady=8)

    def create(self):
        if self.creating:return
        if self.results_version!=self.search_version:
            self.search_status.set('검색 중');return
        selected=self.list.curselection()
        if not selected:
            if not self.results:return
            selected=(0,)
        item=self.results[selected[0]][1]
        profile=dict(self.profile);plan=self.text_plans.get(item['id'],{})
        self.app.status.set('문서 생성 중')
        self.creating=True;self.create_button.state(['disabled'])
        def worker():
            path=None
            try:
                path=reserve_copy(ROOT/item['path'],profile.get('저장폴더') or ROOT/'output',item['name'].split(' · ')[0])
                fields=apply_text_plan(path,automatic_profile_plan(path,profile,plan),profile)
                self.events.put(('created',None,(path,item,fields)))
            except Exception as e:
                if path is not None:path.unlink(missing_ok=True)
                self.events.put(('create_error',None,str(e)))
        threading.Thread(target=worker,daemon=True).start()

    def import_template(self):
        if self.indexing:self.app.status.set('서식 등록 중');return
        path=filedialog.askopenfilename(filetypes=[('한글 서식','*.hwpx')])
        if not path:return
        import hashlib,zipfile
        try:
            with zipfile.ZipFile(path) as z:
                if 'Contents/section0.xml' not in z.namelist():raise ValueError('HWPX 파일이 아닙니다.')
        except (OSError,ValueError,zipfile.BadZipFile) as exc:
            messagebox.showerror('서식 추가',str(exc));return
        digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
        if any(x['id']==digest for x in self.engine.catalog):
            self.app.status.set('등록된 서식');return
        dest=reserve_copy(path,DATA/'templates',Path(path).stem)
        extracted='\n'.join(g['text'] for g in inspect_document(dest)['groups'])
        item={'id':hashlib.sha256(dest.read_bytes()).hexdigest()[:16],'name':Path(path).stem,'path':str(dest),
            'kind':'custom','description':extracted[:900],'search_text':Path(path).stem+' '+extracted[:2200],'fields':{},'rules':[]}
        custom=read_json(DATA/'custom_catalog.json',[]);custom.append(item);save_json(DATA/'custom_catalog.json',custom)
        self.engine.catalog.append(item);self.engine.vectors.pop('templates',None)
        self.indexing=True;self.app.status.set('서식 등록 중')
        def worker():
            try:self.engine.build_index();self.events.put(('indexed',None,None))
            except Exception as e:self.events.put(('index_error',None,str(e)))
        threading.Thread(target=worker,daemon=True).start()

    def poll(self):
        while not self.events.empty():
            kind,version,payload=self.events.get_nowait()
            if kind=='search' and version==self.search_version:
                self.results_version=version
                self.search_status.set(f'{len(payload)}개' if payload else '결과 없음')
                if not self.creating:self.create_button.state(['!disabled'] if payload else ['disabled'])
                self.results=payload;self.list.delete(0,'end')
                for score,item in payload:self.list.insert('end',item['name'])
                if payload:self.list.selection_set(0);self.describe()
                else:self.detail.set('검색 결과 없음')
            elif kind in ('error','create_error','index_error') and (version is None or version==self.search_version):
                if kind=='create_error':self.creating=False;self.create_button.state(['!disabled'])
                if kind=='index_error':self.indexing=False
                if kind=='error':self.search_status.set('검색 실패')
                self.app.status.set(payload)
            elif kind=='created':
                self.creating=False;self.create_button.state(['!disabled'])
                path,item,fields=payload
                self.created[str(path.resolve())]=item;save_json(DATA/'documents.json',self.created)
                self.active=item
                try:os.startfile(path)
                except OSError as exc:self.app.status.set('파일은 생성했지만 열지 못했습니다: '+str(exc));continue
                self.app.root.after(1500,self.app.attach)
                self.app.status.set('문서 생성 완료')
            elif kind=='indexed':self.indexing=False;self.schedule_search();self.app.status.set('서식 등록 완료')
            elif kind=='field_draft':
                self.field_draft_busy=False;self.preview_full_draft(payload)
            elif kind=='field_draft_error':
                self.field_draft_busy=False;self.app.status.set(payload)
        self.app.root.after(100,self.poll)

    def context(self,include_document=False):
        h=self.app.hwp
        if not h:return {'field':'','template':'','facts':{}}
        path=str(Path(h.Path).resolve()) if h.Path else ''
        self.active=self.created.get(path)
        source=(self.active or {}).get('path')
        self.live_validator.set_source(ROOT/source if source else None)
        field=self.live_validator.label_at(h)
        fields=h.GetFieldList(0,0).split('\x02')
        facts={f:h.GetFieldText(f) for f in fields if f and f not in ('서명',)}
        if include_document:
            facts['_document_text']=h.GetTextFile('TEXT','') or ''
            facts['_previous_user_text']=self.live_validator._previous_text(h,tuple(h.GetPos()),field)
        return {'field':field,'template':(self.active or {}).get('name',''),'facts':facts}

    def track_error(self):
        """Return the issue at the caret (or None). Display is decided once per tick
        by the app, so the box is never hidden and re-shown within one tick."""
        h=self.app.hwp
        if not h:return None
        name=h.GetCurFieldName(0)
        issue=next((x for x in self.current_issues if name and x['field']==name),None)
        if not issue:
            pos=tuple(h.GetPos());last=self.live_validator.last
            if last and last[0]==(str(h.Path),pos[0],pos[1]):
                # Sentence verdicts are shown through relevance_for (caret sentence first).
                issue=next((i for i in self.live_validator.issues if i.get('kind')!='sentence'),None)
        return issue

    def current_label(self):
        h=self.app.hwp
        if not h:return ''
        return self.live_validator.label_at(h)

    def begin_document_check(self):
        if getattr(self,'manual_scan',None):return
        if not self.app.hwp:self.app.status.set('한글 연결 필요');return
        h=self.app.hwp
        if h.GetSelectedPos()[0]:self.app.status.set('선택 영역 해제 필요');return
        from live_validation import iter_labeled_document
        ctx=self.context();self.check_document(auto=True)
        scan=iter_labeled_document(h,self.live_validator,ctx['template']);self.manual_scan=scan
        revision=self.app.keys.revision;path=str(h.Path);initial=tuple(h.GetPos());found=[];steps=[0]
        def stop(message):
            current=tuple(h.GetPos())
            try:scan.close()
            finally:h.SetPos(*current);self.manual_scan=None
            self.app.status.set(message)
        def advance():
            import time
            try:
                if self.app.hwp is not h or str(h.Path)!=path or self.app.keys.revision!=revision or tuple(h.GetPos())!=initial or h.GetSelectedPos()[0]:
                    stop('문서 입력 또는 커서 이동으로 전체 검사를 중단했습니다. 필요하면 다시 검사하세요.');return
                deadline=time.monotonic()+.03
                while time.monotonic()<deadline:
                    item=next(scan);steps[0]+=1
                    if item is not None:found.append(item)
                self.app.status.set(f'문서 검사 중 · {steps[0]}단계 · 확인 필요 {len(found)}개')
                self.app.root.after(30,advance)
            except StopIteration:
                self.manual_scan=None;self.current_issues=[i for i in self.current_issues if 'pos' not in i]+found
                self.issues.delete(0,'end')
                for issue in self.current_issues:self.issues.insert('end',f"{issue['field']} — {issue['reason']}")
                self.reason.set('오류 항목 선택' if self.current_issues else '형식 오류 없음')
                self.app.status.set(f'문서 검사 완료 · 확인 필요 {len(self.current_issues)}개')
            except Exception as exc:
                try:stop('문서 검사 중단: '+str(exc))
                except Exception:self.manual_scan=None;self.app.status.set('연결 끊김')
        advance()

    def check_document(self,auto=False):
        if not self.app.hwp:return
        h=self.app.hwp
        if h.GetSelectedPos()[0]:return
        ctx=self.context();rules=(self.active or {}).get('rules',[])
        token=(h.Path,tuple(sorted(ctx['facts'].items())))
        if auto and token==self.validation_token:return
        self.validation_token=token
        self.current_issues=validate(ctx['facts'],rules,required=not auto)
        if not auto:
            from live_validation import check_labeled_document
            self.current_issues.extend(check_labeled_document(h,self.live_validator,ctx['template']))
        self.issues.delete(0,'end')
        for issue in self.current_issues:self.issues.insert('end',f"{issue['field']} — {issue['reason']}")
        self.reason.set('형식 오류 없음' if not self.current_issues else '오류 항목 선택')
        if auto and not ctx['facts'] and not self.current_issues:
            self.reason.set('검사 대상 없음')
        # Only named fields are formatted. Restore their prior uniform colour after correction.
        errors={x['field']:x for x in self.current_issues if 'pos' not in x}
        before=dict(self.original_colors)
        if not errors and not any(k[0]==h.Path for k in self.original_colors):return
        pos=tuple(h.GetPos())
        try:
            for field in set(errors)|{k[1] for k in self.original_colors if k[0]==h.Path}:
                key=(h.Path,field)
                if not h.MoveToField(field,True,True,True):continue
                action=h.CreateAction('CharShape');params=action.CreateSet();action.GetDefault(params)
                if field in errors:
                    if key not in self.original_colors:self.original_colors[key]=params.Item('TextColor')
                    if params.Item('TextColor')!=h.RGBColor(255,0,0):
                        params.SetItem('TextColor',h.RGBColor(255,0,0));action.Execute(params)
                elif key in self.original_colors:
                    params.SetItem('TextColor',self.original_colors.pop(key));action.Execute(params)
        finally:h.SetPos(*pos)
        if self.original_colors!=before:
            save_json(DATA/'field_colors.json',[{'key':list(k),'color':v} for k,v in self.original_colors.items()])

    def check_live_paragraph(self):
        h=self.app.hwp
        if not h:return
        path=str(Path(h.Path).resolve()) if h.Path else ''
        self.active=self.created.get(path)
        source=(self.active or {}).get('path')
        self.live_validator.set_source(ROOT/source if source else None)
        label=self.live_validator.label_at(h)
        issues=self.live_validator.check(h,(self.active or {}).get('name',''),label=label)
        if issues:
            message='입력 오류 '+str(len(issues))+'개: '+issues[0]['reason']
            self.reason.set('현재 입력: '+' / '.join(i['reason'] for i in issues))
        elif self.live_validator.last:
            review=self.live_validator.semantic;scorer=self.live_validator.relevance
            relevance=self.live_validator.relevance_for(h)
            message=(scorer.error if scorer and scorer.error else review.error if review and review.error else
                     '관련도: '+relevance['reason'] if relevance else
                     '문단 검사 완료')
        else:return
        if self.app.status.get()!=message:self.app.status.set(message)

    def explain(self,*_):
        selected=self.issues.curselection()
        if selected:self.reason.set(self.current_issues[selected[0]]['reason'])

    def goto_issue(self):
        selected=self.issues.curselection()
        if selected and self.app.hwp:
            issue=self.current_issues[selected[0]]
            if 'pos' in issue:self.app.hwp.SetPos(*issue['pos'])
            else:self.app.hwp.MoveToField(issue['field'],True,True,True)

    def apply_profile_active(self):
        h=self.app.hwp
        if not h:return
        if h.Path and Path(h.Path).resolve().is_relative_to((ROOT/'data').resolve()):return
        import datetime as dt
        fields=set(h.GetFieldList(0,0).split('\x02'))
        values=dict(self.profile);values['작성일']=dt.date.today().isoformat()
        for name in ('이름','부서','직위','전화번호','회사명','사업자등록번호','법인등록번호','주소','전자우편','작성일'):
            if name in fields and not h.GetFieldText(name).strip() and values.get(name):h.PutFieldText(name,values[name])
        # Do not modify a collected source document even in the editor.
        count=fill_empty_profile_cells(h,self.profile)
        from signature_fill import fill_signature
        try:signatures=fill_signature(h,self.profile)
        except Exception as exc:
            self.app.status.set(f'사용자 정보 {count}개 적용. 서명 확인 필요: {exc}');return
        self.app.status.set(f'정보 {count}개 · 서명 {signatures}개 적용' if count or signatures else '적용 항목 없음')
