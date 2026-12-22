"""Retrieve original-document context without claiming it is a completed answer."""
import re
from writing_quality import classify_reference

def compact(s):return re.sub(r'\s+','',s)

def original_context(engine,prefix,field,template):
    selected=[x for x in engine.catalog if x['name']==template]
    ids={x['id'] for x in selected}
    exact=[x for x in engine.corpus if x['id'].split('_')[0] in ids]
    if not exact and selected:
        from app_core import ROOT
        from hwpx_preserve import inspect_document
        for source in selected:
            info=inspect_document(ROOT/source['path'])
            for group in info['groups']:
                if group['text'].strip():
                    exact.append({'id':source['id']+'_'+group['id'],'title':source['name'],
                        'text':group['text'],'source_url':source.get('source_url',''),
                        'locations':[group['id']]})
    family=next((k for k in ('이의신청','기간연장','제품소개','제품규격','생산설비','조달적합성') if k in compact(template)),'')
    candidates=list(exact)
    # Semantic search supplements the current original only within the same form family.
    if family and not exact:
        for score,row in engine.search(' '.join((template,field,prefix[-150:])),'corpus',12):
            if score>=.4 and family in compact(row['title']) and row not in candidates:candidates.append(row)
    if not candidates:return []
    pattern=re.compile(r'\s*'.join(map(re.escape,field))) if field else None
    candidates.sort(key=lambda x:(x not in exact,not(pattern and pattern.search(x['text']))))
    refs=[];seen=set()
    for row in candidates:
        text=row['text'];match=pattern.search(text) if pattern else None
        snippet=text[max(0,match.start()-80):match.end()+650] if match else text[:650]
        identity=compact(snippet)
        if identity in seen:continue
        seen.add(identity)
        role=classify_reference(snippet)
        refs.append({'title':row['title'],'text':snippet,'source_url':row.get('source_url',''),
                     'chunk_id':row['id'],'locations':row.get('locations',[]),'role':role,'kind':'source_draft'})
        if len(refs)==3:break
    return refs
