"""Source-linked retrieval and context-preserving completion candidates."""
import hashlib
import json
import re
import threading
from pathlib import Path
import numpy as np
from form_schema import field_spec

VERSION = 1

def compact(text):
    return re.sub(r'\s+', '', text or '')

def fragment_span(prefix):
    # Decimal points and list numbers are not sentence boundaries.
    boundary = 0
    for m in re.finditer(r'[.!?。](?:\s+|$)', prefix):
        if m.start() and prefix[m.start()-1].isdigit():
            continue
        boundary = m.end()
    while boundary < len(prefix) and prefix[boundary].isspace():
        boundary += 1
    return boundary, prefix[boundary:]

def units(text):
    for line in text.splitlines():
        for part in re.split(r'(?<=[다요음함임][.!?。])\s+', line):
            part = ' '.join(part.split()).strip(' ▪◦○□■•')
            if 2 <= len(part) <= 240 and re.search('[가-힣]', part):
                yield part

def role(text):
    if re.search(r'작성|기재|예시|양식|서식|입력하|제출하|첨부하|체크|서명|날인|귀하|년\s*월\s*일|하여야|할 경우|사용한다|말함|적을 것|반드시|(?:정리|명시|적|설명)(?:합니다|습니다|하겠습니다)', text):
        return 'guidance'
    if re.search(r'(?:다|요|음|함|임)[.!?。]$', text):
        return 'sentence'
    return 'word'

# Conservative substitutions: each is an independently auditable augmentation rule.
SYNONYMS = (
    ('재검토', '재심사', '다시 검토'), ('요청합니다', '요청드립니다', '요청하고자 합니다'),
    ('확인합니다', '확인하고자 합니다'), ('관련 자료', '관련된 자료'),
    ('평가 결과', '평가결과'), ('신청 사유', '신청사유'),
    ('주요 특징', '주요 특성'), ('제품의 성능', '제품 성능'),
    ('관련 내용', '관련된 내용'),
)

def variations(text):
    result = {text}
    for group in SYNONYMS:
        for old in group:
            if old not in text:
                continue
            for new in group:
                if new != old:
                    result.add(text.replace(old, new))
    return sorted(result - {text})

def candidate_action(prefix, text):
    start, fragment = fragment_span(prefix)
    # Empty paragraphs receive a whole expression; finished sentences get a next sentence.
    if not fragment:
        return {'mode': 'append', 'remove': '', 'insert': (' ' if prefix and not prefix[-1].isspace() else '') + text,
                'preview': prefix + (' ' if prefix and not prefix[-1].isspace() else '') + text}
    if text.startswith(fragment) and len(text) > len(fragment):
        return {'mode': 'append', 'remove': '', 'insert': text[len(fragment):], 'preview': prefix[:start] + text}
    if compact(text) == compact(fragment):
        return None
    # Retrieval similarity is not permission to overwrite the writer's fragment.
    return None

def safe_text(text, prefix, field):
    if role(text) == 'guidance' or '\n' in text or len(text) > 240:
        return False
    if re.search(r'https?://|@|\d{2,}[-.]\d|존나|씨발|ㅋㅋ|특이사항이 없습니다', text):
        return False
    # Other documents' numbers must never become the current document's facts.
    if set(re.findall(r'\d+', text)) - set(re.findall(r'\d+', prefix)):
        return False
    if any(v in text and v not in prefix for v in ('첨부하', '제출하', '인증받', '획득하', '입증하')):
        return False
    if compact(text) in compact(prefix):
        return False
    return True

def family(title):
    return next((key for key in ('이의','제품규격','제품소개','생산설비','조달적합','사업') if key in compact(title)), '')

def topic_matches(topic,field):
    if not field:return True
    aliases=[('특징','특성','기능'),('신청사유','신청내용','사유','내용'),('성능','품질'),('규격','제원')]
    return topic in field or field in topic or any(topic in group and field in group for group in aliases)

class CompletionBank:
    def __init__(self, engine, directory=None):
        from app_core import LIB
        self.engine = engine
        self.directory = Path(directory or LIB / 'completion')
        self.lock = threading.Lock()
        self.query_cache = {}
        self.rows = []; self.vectors = None; self.sources = []; self.links = None
        path = self.directory / 'bank.json'
        if path.exists():
            payload = json.loads(path.read_text(encoding='utf-8'))
            self.rows = payload['candidates']; self.sources = payload['sources']
            with np.load(self.directory / 'vectors.npz', allow_pickle=False) as values:
                if list(values['ids']) != [r['id'] for r in self.rows]:
                    raise ValueError('추천 데이터와 검색 벡터 버전이 다릅니다. 데이터를 다시 구축하세요.')
                self.vectors = values['vectors']; self.links = values['links']

    def retrieve(self, prefix, field='', template='', position=None, limit=12):
        spec = field_spec(field)
        if spec and spec['kind'] != 'narrative':
            return []
        if self.vectors is None:
            raise RuntimeError('추천 데이터 준비가 필요합니다: python scripts/build_completion_bank.py')
        if len(compact(prefix)) < 2:
            return []
        position = position or {}
        query = ' '.join([template, field, position.get('row', ''), prefix[-220:]])
        with self.lock:
            vector = self.query_cache.get(query)
            if vector is None:
                vector = self.engine.embed([query])[0]
                if len(self.query_cache) >= 128:
                    self.query_cache.clear()
                self.query_cache[query] = vector
        scores = self.vectors @ vector
        # Start with the 100 neighbours attached to the most relevant original units.
        # Original units remain available so exact continuations are not displaced.
        source_ids={s['id'] for s in self.sources if not template or any(template in t or (family(template) and family(template)==family(t)) for t in s['templates'])}
        source_rank={row['source']:float(scores[i]) for i,row in enumerate(self.rows)
                     if row['kind']=='original' and row['source'] in source_ids}
        best_sources=set(sorted(source_rank,key=source_rank.get,reverse=True)[:8])
        allowed={i for i,row in enumerate(self.rows) if row['source'] in best_sources}
        if self.links is not None:
            for i,source in enumerate(self.sources):
                if source['id'] in best_sources:allowed.update(int(x) for x in self.links[i])
        start, fragment = fragment_span(prefix)
        options = []; seen = set()
        # Exact continuation, location affinity, semantic relevance, then diversity.
        ranked = np.argsort(-scores)
        for i in ranked:
            if allowed and int(i) not in allowed and not self.rows[int(i)].get('topic'):continue
            row = self.rows[int(i)]; text = row['text']
            if row.get('topic') and not topic_matches(row['topic'],field):continue
            if not safe_text(text, prefix, field):
                continue
            if fragment and len(fragment) >= 12 and row['role'] == 'word':
                continue
            if row['role']=='word' and fragment and len(fragment.split())>=2:
                continue
            if spec and spec['kind'] == 'narrative' and row['role'] == 'word' and len(text) < 5:
                continue
            action = {}
            exact = bool(fragment and text.startswith(fragment))
            # Printed example product facts are not facts about this user's product.
            if row['kind']=='original' and row['role']=='sentence' and not exact:
                if not ('이의' in template and re.search('요청|신청',text)):continue
            score = float(scores[i])
            if score < (.25 if row.get('topic') and topic_matches(row['topic'],field) else .35) and not exact:
                continue
            titles = row.get('templates', [])
            # Do not cross appeal/product form families when both are known.
            if '이의' in template and not any('이의' in t for t in titles):
                continue
            if '이의' not in template and template and all('이의' in t for t in titles):
                continue
            key = re.sub(r'\s+|[.!?。]', '', text).replace('요청드립니다', '요청합니다').replace('요청하고자합니다', '요청합니다')
            if key in seen:
                continue
            seen.add(key)
            options.append(dict(action, text=text, source=row['source'], kind=row['kind'],
                                id=row['id'], similarity=round(score, 4),
                                rank=score + (.3 if exact else 0) + (.08 if template in titles else 0)
                                + (.18 if re.search('이의|반영되지|누락',prefix) and '요청' in text else 0)))
        options.sort(key=lambda x: -x['rank'])
        chosen = []
        for item in options:
            # Avoid four near-identical paraphrases of a single original.
            if sum(x['source'] == item['source'] for x in chosen) >= 6:
                continue
            chosen.append(item)
            if len(chosen) >= min(16, limit):
                break
        return chosen

    def search(self,prefix,field='',template='',position=None,limit=4,facts=None,cancelled=None):
        from contextual_completion import contextual_choices,grammatical_closures,checked_action
        from phrase_completion import phrase_choices
        spec=field_spec(field)
        if spec and spec['kind']!='narrative':return []
        if not compact(prefix) or compact(prefix).rstrip(':：')==compact(field):return []
        if cancelled and cancelled():return []
        phrases=phrase_choices(prefix,field,template,position,limit)
        if phrases:return phrases
        closures=[]
        for sentence in grammatical_closures(prefix):
            action=checked_action(prefix,sentence)
            if action:closures.append(dict(action,text=action['insert'],kind='phrase',source='grammatical-closure'))
        if closures:return closures[:limit]
        if not hasattr(self,'lexical'):
            from lexical_completion import LexicalCompleter
            self.lexical=LexicalCompleter([r.get('text','') for r in self.engine.corpus])
        lexical=self.lexical.choices(prefix,field,min(4,limit))
        # Word completion should not wait for, or require, a full-sentence generation.
        if lexical and (len(prefix.split())==1 or all(x.get('source')=='corpus-derived-verb-stem' for x in lexical)):return lexical
        # A matching neighbour is useful ranking evidence, but is insufficient
        # to override the meaning of an already-written sentence.
        references=self.retrieve(prefix,field,template,position,12)
        _,fragment=fragment_span(prefix)
        # Adjacent corpus words at a word boundary (e.g. legal "다음 호에")
        # ignore the user's actual clause. Only use vocabulary to finish a word
        # already being typed; generate the next clause from the whole context.
        references += [dict(text=fragment+x['insert'],kind='original-vocabulary',source=x['source'])
                       for x in lexical if not prefix[-1].isspace() and not x['insert'].startswith(' ')]
        # Short word fragments get literal vocabulary completions, never a new sentence.
        if len(prefix.split())==1 and len(prefix)<8:
            words=[]
            for ref in references:
                if ref.get('kind')!='original' or role(ref['text'])!='word':continue
                action=candidate_action(prefix,ref['text'])
                if action and '[' not in ref['text']:
                    words.append(dict(action,text=action['insert'],kind='original',source=ref['source']))
            if words:return words[:min(4,limit)]
        result=contextual_choices(self.engine,prefix,field,template,references,position or {},facts or {},limit,cancelled)
        return result

class ChoiceState:
    """UI-visible choice lifecycle; captures document/position/revision as one token."""
    def __init__(self):
        self.clear()
    def clear(self):
        self.token = None; self.items = []; self.selected = 0
    def present(self, token, items):
        self.token = token; self.items = list(items[:4]); self.selected = 0
    def move(self, step):
        if self.items:
            self.selected = (self.selected + step) % len(self.items)
    def choose(self, token, index=None):
        if token != self.token or not self.items:
            return None
        index = self.selected if index is None else index
        if not 0 <= index < len(self.items):
            return None
        result = self.items[index]; self.clear(); return result
