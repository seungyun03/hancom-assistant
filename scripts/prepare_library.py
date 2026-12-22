"""Build a source-linked template catalogue and retrieval corpus from collected files."""
import _bootstrap
import hashlib,io,json,re,zipfile
from pathlib import Path
import requests
from collect_mss_api import extract
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'data'/'library';OUT.mkdir(parents=True,exist_ok=True)
def main():
    records=json.loads((ROOT/'data/api_collection/manifest.json').read_text(encoding='utf-8'))
    metadata=json.loads((ROOT/'data/api_collection/department_metadata.json').read_text(encoding='utf-8'))
    posts={x['itemId']:x for x in metadata}
    extras=[]
    for a in json.loads((ROOT/'data/api_collection/skipped_attachments.json').read_text(encoding='utf-8')):
        if not a.get('name','').endswith('.zip'):continue
        try:
            archive=OUT/(a['post_id']+'_'+hashlib.sha256(a['url'].encode()).hexdigest()[:8]+'.zip')
            if not archive.exists():
                r=requests.get(a['url'],timeout=60);r.raise_for_status();archive.write_bytes(r.content)
            with zipfile.ZipFile(archive) as z:
                for item in z.infolist():
                    if not item.filename.lower().endswith('.hwpx') or item.file_size>50_000_000:continue
                    raw=z.read(item);paragraphs,tables=extract(raw)
                    digest=hashlib.sha256(raw).hexdigest()
                    dest=OUT/(digest+'.hwpx');dest.write_bytes(raw)
                    text_path=OUT/(digest+'.json');text_path.write_text(json.dumps(paragraphs,ensure_ascii=False),encoding='utf-8')
                    name=item.filename
                    if not item.flag_bits&0x800:
                        try:name=name.encode('cp437').decode('cp949')
                        except UnicodeError:pass
                    post=posts[a['post_id']]
                    extras.append({'file':str(dest.relative_to(ROOT)),'extracted_file':str(text_path.relative_to(ROOT)),
                        'sha256':digest,'original_name':name,'title':post['title'],'source_url':post.get('viewUrl',''),
                        'department':post.get('writerPosition',''),'post_id':a['post_id'],'status':'validated'})
        except Exception as e:print('ZIP failed',a['post_id'],type(e).__name__,flush=True)
    (OUT/'zip_manifest.json').write_text(json.dumps(extras,ensure_ascii=False,indent=2),encoding='utf-8')
    catalogue=[];chunks=[];seen=set()
    for rec in records+extras:
        if rec.get('status')!='validated' or rec['sha256'] in seen:continue
        seen.add(rec['sha256'])
        paragraphs=json.loads((ROOT/rec['extracted_file']).read_text(encoding='utf-8'))
        content='\n'.join(x['text'] for x in paragraphs)
        name=Path(rec['original_name'].replace('\\','/')).stem
        is_form=bool(re.search('서식|신청서|계획서|소개서|규격서|확인서|동의서|보고서|증명서|양식',name)) and not re.search('유의|공고|보도|지원내용|제외',name)
        if is_form:
            catalogue.append({'id':rec['sha256'][:16],'name':name.replace('_',' '),'path':rec['file'],
                'description':content[:900],'source_url':rec.get('source_url',''),'department':rec.get('department','기술개발과'),
                'kind':'public','fields':{},'rules':[], 'search_text':name+' '+content[:2200]})
        # Preserve whole paragraphs where feasible and retain their source pointers.
        group=[];size=0
        for p in paragraphs:
            group.append(p);size+=len(p['text'])
            if size>=800:
                chunks.append({'id':f"{rec['sha256'][:16]}_{len(chunks)}",'title':name,'source_url':rec.get('source_url',''),
                    'text':'\n'.join(v['text'] for v in group),'locations':[(v['section'],v['paragraph_index']) for v in group]});group=[];size=0
        if group:chunks.append({'id':f"{rec['sha256'][:16]}_{len(chunks)}",'title':name,'source_url':rec.get('source_url',''),
            'text':'\n'.join(v['text'] for v in group),'locations':[(v['section'],v['paragraph_index']) for v in group]})
    for name,obj in [('catalog.json',catalogue),('corpus.json',chunks)]:
        (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'public_templates':len(catalogue),'chunks':len(chunks),'zip_hwpx':len(extras),'unique_documents':len(seen)}),flush=True)
if __name__=='__main__':main()
