"""Collect MSS API metadata and department-scoped HWPX. No external AI calls."""
import _bootstrap
import concurrent.futures
import csv
import hashlib
import io
import json
import math
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'api_collection'
DEPARTMENT = '기술개발과'
SERVICES = {'15113297': ('mssBizService_v2/getbizList_v2', '사업공고'),
            '15113299': ('mssPressService_v2/getPressList_v2', '보도자료')}

def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def get_page(ident, route, page, key):
    path = OUT / f'{ident}_page{page}.xml'
    if path.exists():
        tree = ET.fromstring(path.read_text(encoding='utf-8'))
        if tree.findtext('.//resultCode') == '00':
            return tree
    for attempt in range(3):
        try:
            response = requests.get('https://apis.data.go.kr/1421000/'+route,
                params={'serviceKey':key,'pageNo':page,'numOfRows':100,
                        'startDate':'2024-01-01','endDate':'2026-12-07'},timeout=45)
            text = response.content.decode('utf-8-sig').replace(key, '[REDACTED]')
            tree = ET.fromstring(text)
            if response.status_code != 200 or tree.findtext('.//resultCode') != '00':
                raise ValueError('API non-success response')
            path.write_text(text, encoding='utf-8')
            return tree
        except Exception:
            if attempt == 2:
                raise RuntimeError(f'API failed: {ident} page {page}') from None
            time.sleep(2)

def parse_item(node, ident, category):
    record = {child.tag:child.text or '' for child in node if child.tag not in ('fileName','fileUrl')}
    names = [n.text or '' for n in node.findall('fileName')]
    urls = [n.text or '' for n in node.findall('fileUrl')]
    record.update(api_id=ident, category=category,
                  attachments=[{'name':n,'url':u} for n,u in zip(names,urls)],
                  attachment_pairing_valid=len(names)==len(urls))
    return record

def own_text(node):
    values=[]
    for child in node:
        tag=child.tag.rsplit('}',1)[-1]
        if tag == 'p':
            continue
        if tag == 't':
            values.append(''.join(child.itertext()))
        else:
            values.extend(own_text(child))
    return values

def extract(raw):
    z=zipfile.ZipFile(io.BytesIO(raw))
    sections=sorted((n for n in z.namelist() if re.fullmatch(r'Contents/section\d+\.xml',n)),
                    key=lambda n:int(re.search(r'section(\d+)',n).group(1)))
    if not sections:
        raise ValueError('Not an HWPX document')
    if sum(z.getinfo(n).file_size for n in sections) > 50_000_000:
        raise ValueError('Expanded XML too large')
    paragraphs=[]
    table_count=0
    for section in sections:
        root=ET.fromstring(z.read(section))
        table_count += sum(n.tag.rsplit('}',1)[-1]=='tbl' for n in root.iter())
        for index,node in enumerate(n for n in root.iter() if n.tag.rsplit('}',1)[-1]=='p'):
            text=''.join(own_text(node)).strip()
            if text:
                paragraphs.append({'section':section,'paragraph_index':index,'text':text})
    return paragraphs,table_count

def download(task):
    item,attachment=task
    result={'api_id':item['api_id'],'post_id':item.get('itemId'), 'category':item['category'],
            'title':item.get('title'), 'department':item.get('writerPosition'),
            'source_url':item.get('viewUrl'), 'original_name':attachment['name'],
            'download_url':attachment['url'],'license_api':'이용허락범위 제한 없음',
            'document_role':'unclassified', 'template_ready':False}
    try:
        parsed=urlparse(attachment['url'])
        if parsed.scheme not in ('https','http') or parsed.hostname not in ('www.mss.go.kr','mss.go.kr'):
            raise ValueError('Unexpected attachment host')
        url=attachment['url'].replace('http://','https://',1)
        safe=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',attachment['name'])[:140]
        name=f"{item['api_id']}_{item.get('itemId')}_{safe}"
        path=OUT/'files'/name
        if path.exists():
            raw=path.read_bytes()
        else:
            response=requests.get(url,timeout=60)
            if response.status_code != 200:
                raise ValueError('Attachment HTTP '+str(response.status_code))
            raw=response.content
        paragraphs,tables=extract(raw)
        path.write_bytes(raw)
        digest=hashlib.sha256(raw).hexdigest()
        save(OUT/'extracted'/(digest+'.json'),paragraphs)
        result.update(status='validated',file=str(path.relative_to(ROOT)),sha256=digest,
                      bytes=len(raw),paragraphs=len(paragraphs),tables=tables,
                      extracted_file=str((OUT/'extracted'/(digest+'.json')).relative_to(ROOT)))
    except Exception as exc:
        result.update(status='failed',error=type(exc).__name__)
    return result

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for name in ('files','extracted'):
        (OUT/name).mkdir(exist_ok=True)
    key=dict(line.split('=',1) for line in (ROOT/'.env').read_text().splitlines() if '=' in line)['DATA_GO_KR_SERVICE_KEY']
    all_items=[]
    totals={}
    for ident,(route,category) in SERVICES.items():
        first=get_page(ident,route,1,key)
        total=int(first.findtext('.//totalCount'))
        totals[category]=total
        pages=math.ceil(total/int(first.findtext('.//numOfRows') or 100))
        for page in range(1,pages+1):
            tree=first if page==1 else get_page(ident,route,page,key)
            all_items.extend(parse_item(n,ident,category) for n in tree.findall('.//item'))
            print(f'{category}: page {page}/{pages}',flush=True)
            time.sleep(.2)
    save(OUT/'all_metadata.json',all_items)
    selected=[x for x in all_items if DEPARTMENT in x.get('writerPosition','')]
    save(OUT/'department_metadata.json',selected)
    tasks=[]
    skipped=[]
    for item in selected:
        if not item['attachment_pairing_valid']:
            skipped.append({'post_id':item.get('itemId'),'reason':'attachment_pairing_mismatch'})
            continue
        for a in item['attachments']:
            if a['name'].lower().endswith('.hwpx'):
                tasks.append((item,a))
            else:
                skipped.append({'post_id':item.get('itemId'),**a,'reason':'not_direct_hwpx'})
    save(OUT/'skipped_attachments.json',skipped)
    print(f'Selected posts {len(selected)}, HWPX attachments {len(tasks)}',flush=True)
    results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(download,tasks):
            results.append(result)
            save(OUT/'manifest.json',results)
            if len(results)%10==0:
                print(f'Downloaded {len(results)}/{len(tasks)}',flush=True)
    valid=[x for x in results if x['status']=='validated']
    summary={'period':['2024-01-01','2026-12-07'],'department':DEPARTMENT,'api_totals':totals,
             'metadata_count':len(all_items),'selected_posts':len(selected),'hwpx_attachments':len(tasks),
             'validated':len(valid),'failed':len(results)-len(valid),
             'unique_sha256':len({x['sha256'] for x in valid}),
             'bytes':sum(x['bytes'] for x in valid),'skipped_attachments':len(skipped),
             'limitations':['ZIP and HWP attachments not processed','No template classification or RAG indexing yet',
                            'Paragraph extraction retains section/index but is not a table-aware RAG representation']}
    save(OUT/'summary.json',summary)
    if results:
        fields=['status','category','department','title','original_name','file','source_url','download_url','sha256','template_ready']
        with (OUT/'inventory.csv').open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(results)
    print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()
