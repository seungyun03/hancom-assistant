"""Compare untouched template paragraphs at the same table location, not globally."""
import re
from form_inventory import inventory
from form_schema import compact

def coordinates(h):
    m=re.search(r'\(([A-Z]+)(\d+)\)',str(h.KeyIndicator()[-1]))
    if not m:return None
    col=0
    for ch in m[1]:col=col*26+ord(ch)-64
    return int(m[2])-1,col-1

def first_text(h):
    h.InitScan(0,0x11,0,0,0,2147483647)
    try:
        lines=h.GetText()[1].strip().splitlines()
        return lines[0] if lines else ''
    finally:h.ReleaseScan()

class TemplateBaseline:
    def __init__(self,path):
        self.tables={};self.cache={};self.coordinate_texts={}
        if not path:return
        for cell in inventory(path):
            self.tables.setdefault((cell['section'],cell['table']),[]).append(cell)
            self.coordinate_texts.setdefault((cell['row'],cell['col']),set()).update(compact(p) for p in cell['text'].split('\n'))
    def original_paragraph(self,h,text):
        if not self.tables:return False
        original=tuple(h.GetPos());address=coordinates(h)
        if not original[0] or address is None:return False
        if compact(text) not in self.coordinate_texts.get(address,set()):return False
        key=(str(h.Path),original[0])
        if key not in self.cache:
            try:
                # Read the top-left cell to identify the table; no selection or edits.
                visited=set()
                for _ in range(1024):
                    at=tuple(h.GetPos());coord=coordinates(h)
                    if at[0] in visited or coord is None:break
                    visited.add(at[0])
                    if coord==(0,0):break
                    h.Run('TableUpperCell' if coord[0]>0 else 'TableLeftCell')
                heading=first_text(h)
                row_text={};row_seen=set()
                for _ in range(256):
                    coord=coordinates(h);at=tuple(h.GetPos())
                    if not coord or coord[0]>1 or at[0] in row_seen:break
                    row_seen.add(at[0]);row_text[coord]=compact(first_text(h));h.Run('TableRightCell')
                matches=[]
                for table,cells in self.tables.items():
                    first=next((c for c in cells if c['row']==0 and c['col']==0),None)
                    if first and compact(first['text'].split('\n')[0])==compact(heading):
                        def agrees(coord,value):
                            cell=next((c for c in cells if c['row']<=coord[0]<c['row']+c['rows'] and c['col']<=coord[1]<c['col']+c['cols']),None)
                            return cell is not None and (not cell['text'].strip() or compact(cell['text'].split('\n')[0])==value)
                        if all(agrees(coord,value) for coord,value in row_text.items()):matches.append(table)
                self.cache[key]=matches
                for list_id in visited|row_seen:self.cache.setdefault((str(h.Path),list_id),matches)
            finally:h.SetPos(*original)
        matches=self.cache[key]
        if not matches:return False
        # Ambiguous tables must all agree: never exempt another table's example value.
        for table in matches:
            cell=next((c for c in self.tables[table] if (c['row'],c['col'])==address),None)
            if not cell or compact(text) not in [compact(p) for p in cell['text'].split('\n')]:return False
        return True
