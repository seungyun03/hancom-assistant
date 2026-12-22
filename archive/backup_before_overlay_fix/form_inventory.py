"""Inspect every original table cell, including empty cells omitted by text extraction."""
import zipfile,re
from xml.etree import ElementTree as ET
from form_schema import field_spec
HP='{http://www.hancom.co.kr/hwpml/2011/paragraph}'

def inventory(path):
    result=[]
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if re.fullmatch(r'Contents/section\d+\.xml',n)):
            root=ET.fromstring(z.read(name))
            for index,table in enumerate(root.iter(HP+'tbl')):
                cells=[]
                for row in table.findall(HP+'tr'):
                    for cell in row.findall(HP+'tc'):
                        addr=cell.find(HP+'cellAddr');span=cell.find(HP+'cellSpan')
                        paras=cell.findall('./'+HP+'subList/'+HP+'p')
                        texts=[''.join(''.join(t.itertext()) for t in p.findall('./'+HP+'run/'+HP+'t')).strip() for p in paras]
                        first=next((t for t in texts if t),'')
                        spec=field_spec(first)
                        if spec and spec['kind']=='identifier' and not spec['length']:
                            hint=re.fullmatch(r'\(\s*(\d{1,2})\s*자리\s*\)',texts[1]) if len(texts)>1 else None
                            if hint:spec=dict(spec,length=int(hint[1]))
                        cells.append({'section':name,'table':index,'row':int(addr.get('rowAddr')),'col':int(addr.get('colAddr')),
                                      'rows':int(span.get('rowSpan')),'cols':int(span.get('colSpan')),
                                      'text':'\n'.join(texts),'label':first if spec else '', 'spec':spec})
                for cell in cells:
                    if not cell['spec']:
                        left=[c for c in cells if c['spec'] and c['row']<=cell['row']<c['row']+c['rows'] and c['col']+c['cols']==cell['col']]
                        above=[c for c in cells if c['spec'] and c['col']<=cell['col']<c['col']+c['cols'] and c['row']<cell['row']]
                        parent=left[0] if left else max(above,key=lambda c:c['row']) if above else None
                        if parent:cell['inferred_spec']=parent['spec'];cell['relation']='left' if left else 'above'
                result.extend(cells)
    return result

def live_labels(h):
    root=ET.fromstring(h.GetTextFile('HWPML2X',''))
    labels=set()
    for cell in root.iter('CELL'):
        p=cell.find('./PARALIST/P')
        if p is None:continue
        text=''.join(n.text or '' for n in p.findall('./TEXT/CHAR')).strip()
        if field_spec(text):labels.add(text)
    return sorted(labels,key=lambda x:(-len(x),x))
