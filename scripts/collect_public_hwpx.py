import _bootstrap
import hashlib
import io
import json
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin, unquote
import xml.etree.ElementTree as ET

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent / 'data' / 'public_hwpx'
ROOT.mkdir(parents=True, exist_ok=True)
SESSION = requests.Session()
SESSION.headers['User-Agent'] = 'PublicDocumentResearch/0.1'

def fetch(url):
    r = SESSION.get(url, timeout=45)
    r.raise_for_status()
    r.encoding = 'utf-8'
    return r

def main():
    api_checks = []
    for api_id in ['15113297', '15113299', '15162042']:
        url = f'https://www.data.go.kr/data/{api_id}/openapi.do'
        r = fetch(url)
        (ROOT / f'api_{api_id}.html').write_text(r.text, encoding='utf-8')
        text = ' '.join(BeautifulSoup(r.text, 'html.parser').get_text(' ', strip=True).split())
        snippets = {}
        for term in ['심의유형', '자동승인', '신청 가능 트래픽', '이용허락범위']:
            p = text.find(term)
            snippets[term] = text[max(0, p-30):p+220] if p >= 0 else None
        api_checks.append({'id': api_id, 'url': url, 'evidence': snippets})
    (ROOT / 'api_checks.json').write_text(json.dumps(api_checks, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(api_checks, ensure_ascii=False, indent=2))

    records = []
    pages = [('1064648', '310'), ('1064639', '86'), ('1068213', '86'), ('1066273', '86')]
    for post, board in pages:
        page_url = f'https://www.mss.go.kr/site/smba/ex/bbs/View.do?bcIdx={post}&cbIdx={board}'
        html = fetch(page_url).text
        (ROOT / f'source_{post}.html').write_text(html, encoding='utf-8')
        soup = BeautifulSoup(html, 'html.parser')
        page_text = soup.get_text(' ', strip=True)
        for index, a in enumerate(soup.select('a[href*="/common/board/Download.do"]')):
            href = a.get('href', '')
            if '.hwpx' not in href.lower():
                continue
            url = urljoin(page_url, href)
            item = {'source_url': page_url, 'download_url': url, 'post_id': post,
                    'collection_method': 'public_attachment_no_auth_not_openapi',
                    'department_evidence': '기술개발과' if '기술개발과' in page_text else None,
                    'attachment_context': a.parent.get_text(' ', strip=True),
                    'reuse_status': 'source_license_review_required'}
            try:
                response = fetch(url)
                raw = response.content
                z = zipfile.ZipFile(io.BytesIO(raw))
                sections = sorted(n for n in z.namelist() if re.fullmatch(r'Contents/section\d+\.xml', n))
                if not sections:
                    raise ValueError('No HWPX sections')
                digest = hashlib.sha256(raw).hexdigest()
                name = f'{post}_{index+1}_{digest[:10]}'
                (ROOT / f'{name}.hwpx').write_bytes(raw)
                chunks = []
                for section in sections:
                    tree = ET.fromstring(z.read(section))
                    for p in tree.iter():
                        if p.tag.rsplit('}', 1)[-1] == 'p':
                            def own_text(node):
                                parts = []
                                for child in node:
                                    tag = child.tag.rsplit('}', 1)[-1]
                                    if tag == 'p':
                                        continue
                                    if tag == 't':
                                        parts.append(''.join(child.itertext()))
                                    else:
                                        parts.extend(own_text(child))
                                return parts
                            text = ''.join(own_text(p))
                            if text.strip():
                                chunks.append({'section': section, 'text': text})
                (ROOT / f'{name}.json').write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding='utf-8')
                original_name = unquote(response.headers.get('Content-Disposition', '').split('filename=')[-1].strip('"'))
                item.update(file=f'{name}.hwpx', original_name=original_name, sha256=digest, size=len(raw), paragraphs=len(chunks),
                            content_disposition=response.headers.get('Content-Disposition'), status='downloaded_valid_hwpx')
            except Exception as e:
                item.update(status='failed', error=str(e))
            records.append(item)
            print(json.dumps(item, ensure_ascii=False))
            time.sleep(0.3)
    (ROOT / 'manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Downloaded:', sum(x['status'] == 'downloaded_valid_hwpx' for x in records))

if __name__ == '__main__':
    main()
