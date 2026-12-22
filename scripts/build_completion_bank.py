"""Build auditable augmentation pool and 100 semantic neighbours per original unit."""
import _bootstrap
import json
import hashlib
from collections import defaultdict
import numpy as np
from app_core import Engine, LIB, ROOT, save_json
from hwpx_preserve import inspect_document
from completion_bank import units, role, variations, VERSION

def main():
    directory = LIB / 'completion'; directory.mkdir(parents=True, exist_ok=True)
    engine = Engine(); originals = {}
    for template in engine.catalog:
        for group in inspect_document(ROOT / template['path'])['groups']:
            for text in units(group['text']):
                key = hashlib.sha256(text.encode()).hexdigest()[:16]
                row = originals.setdefault(key, {'id':key, 'text':text, 'templates':[], 'locations':[]})
                if template['name'] not in row['templates']:
                    row['templates'].append(template['name'])
                row['locations'].append({'template_id':template['id'], 'group':group['id']})
    rows = []
    for source in originals.values():
        for text in [source['text']] + variations(source['text']):
            rows.append({'id':hashlib.sha256((source['id']+'|'+text).encode()).hexdigest()[:20],
                         'text':text,'role':role(text),'source':source['id'],
                         'templates':source['templates'],
                         'kind':'original' if text == source['text'] else 'augmented'})
    # Additional locally generated, source-conditioned expressions are optional build input.
    generated = directory / 'generated.json'
    if generated.exists():
        for row in json.loads(generated.read_text(encoding='utf-8')):
            if row['source'] not in originals: continue
            source = originals[row['source']]
            rows.append(dict(row, id=hashlib.sha256((row['source']+'|'+row['text']).encode()).hexdigest()[:20],
                             templates=source['templates'], role=role(row['text']), kind='augmented'))
    rows = list({r['id']:r for r in rows}.values())
    cache_path=directory/'embedding_cache.npz'
    cache={}
    if cache_path.exists():
        with np.load(cache_path,allow_pickle=False) as old:
            cache=dict(zip(old['texts'].tolist(),old['vectors']))
    missing=list(dict.fromkeys(r['text'] for r in rows if r['text'] not in cache))
    for i in range(0,len(missing),32):
        batch=missing[i:i+32]; values=engine.embed(batch)
        cache.update(zip(batch,values))
        if i%320==0: print('embed',i,len(missing),flush=True)
    np.savez_compressed(cache_path,texts=np.array(list(cache)),vectors=np.stack(list(cache.values())))
    vectors=np.stack([cache[r['text']] for r in rows])
    sources=list(originals.values()); links=[]
    for source in sources:
        scores=vectors@cache[source['text']]
        # Associated expressions, not 100 fake synonyms or invented factual answers.
        indexes=[int(i) for i in np.argsort(-scores) if rows[int(i)]['text']!=source['text']]
        links.append(indexes[:100])
    np.savez_compressed(directory/'vectors.npz',ids=np.array([r['id'] for r in rows]),vectors=vectors,links=np.array(links,dtype=np.int32))
    save_json(directory/'bank.json',{'version':VERSION,'sources':sources,'candidates':rows})
    report={'source_units':len(sources),'original_candidates':sum(r['kind']=='original' for r in rows),
            'augmented_candidates':sum(r['kind']=='augmented' for r in rows),'linked_candidates_per_source':100,
            'total_links':len(sources)*100,'method':'conservative lexical variants + source-topic controlled templates + semantic neighbours',
            'note':'100 linked expressions per source; not 100 verified synonyms or factual examples. Guidance is indexed but excluded from insertion.'}
    save_json(directory/'build_report.json',report);print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
