"""Where is the caret in the ORIGINAL form?

The original HWPX (XML) is read once: every table cell with its row/column, its
original text (label, guidance) and the row header / table title around it, plus
the body paragraphs under each numbered heading. The caret's cell address comes
from Hancom's KeyIndicator ("(B4)"), so the lookup does not move the caret.

Used to (1) know the field even when the user typed right after the label
("주소kumohUniv") and (2) ground suggestions on the original text at that place.
"""
import re

from form_schema import compact, field_spec
from template_baseline import coordinates, first_text

HEADING = re.compile(r'(?:\d+(?:\.\d+)*\.?|\d+\)|[①-⑳]|[가-하]\.|[□■○◦•-])\s*([가-힣A-Za-z][^:：.!?。]{0,30})')


def first_line(text):
    lines = [x for x in (text or '').split('\n') if x.strip()]
    return lines[0].strip() if lines else ''


class FormMap:
    def __init__(self, path=None):
        self.cells = []
        self.body = []
        if not path:
            return
        from form_inventory import inventory
        from hwpx_preserve import inspect_document
        self.cells = inventory(path)
        self.body = [g['text'].strip() for g in inspect_document(path)['groups']
                     if ':table' not in g['id'] and g['text'].strip()]

    # ---------- table cells ----------
    def original_instruction(self,h,text):
        """Exact original paragraph in an unambiguously headed instruction cell.

        Long merged cells can defeat top-left-table navigation. Match their own
        heading and coordinates; every matching source cell must agree.
        """
        address=coordinates(h)
        if address is None:return False
        here=compact(first_text(h));matches=[]
        for cell in self.cells:
            head=compact(first_line(cell['text']))
            if (cell['row'],cell['col'])==address and len(head)>=20 and here==head:matches.append(cell)
        return bool(matches) and all(compact(text) in {compact(line) for line in c['text'].splitlines()} for c in matches)

    def cell(self, h):
        """Original cell under the caret, or None when it cannot be told apart."""
        if not self.cells:
            return None
        pos = tuple(h.GetPos())
        if not pos[0]:
            return None
        address = coordinates(h)
        if address is None:
            return None
        here = compact(first_text(h))
        candidates = [c for c in self.cells if (c['row'], c['col']) == address]
        best, size = None, 0
        for cell in candidates:
            head = compact(first_line(cell['text']))
            # The typed value may be glued to the printed label ("주소kumohUniv").
            if head and here.startswith(head) and len(head) > size:
                best, size = cell, len(head)
        if best:
            return best
        empty = [c for c in candidates if not c['text'].strip()]
        return empty[0] if len(empty) == 1 else None

    def context(self, cell):
        """Original text around a cell: table title, row headers, its own label and guidance."""
        if not cell:
            return {}
        table = [c for c in self.cells if (c['section'], c['table']) == (cell['section'], cell['table'])]
        title = next((first_line(c['text']) for c in table if c['row'] == 0 and c['col'] == 0 and c is not cell), '')
        headers = [first_line(c['text']) for c in sorted(table, key=lambda c: c['col'])
                   if c['col'] + c['cols'] <= cell['col'] and c['row'] <= cell['row'] < c['row'] + c['rows']
                   and first_line(c['text'])]
        lines = [x.strip() for x in cell['text'].split('\n') if x.strip()]
        label = cell.get('label') or (lines[0] if lines and field_spec(lines[0]) else '')
        guide = ' '.join(lines[1:] if label and lines and compact(lines[0]) == compact(label) else lines)
        return {'title': title, 'row': ' / '.join(headers[-2:]), 'field': label,
                'guide': guide[:200], 'kind': (field_spec(label) or {}).get('kind', '')}

    # ---------- body paragraphs ----------
    def section(self, heading):
        """Original body text printed under a numbered heading (guidance or example lines)."""
        key = compact(heading)
        if not key:
            return ''
        for index, text in enumerate(self.body):
            match = HEADING.fullmatch(text)
            if match and compact(match[1]) == key:
                out = []
                for following in self.body[index + 1:index + 4]:
                    if HEADING.fullmatch(following):
                        break
                    out.append(following)
                return ' '.join(out)[:200]
        return ''
