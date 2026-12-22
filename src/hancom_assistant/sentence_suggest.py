"""Sentence-unit inline completion (coding-agent style), local model only.

- Mid-sentence  : finish the current sentence up to its period.
- After a period: propose exactly one next sentence.
Several candidates are generated, filtered (no new numbers, no repetition, formal ending)
and the one most related to the original form (embedding relevance) is shown.
"""
import json
import re

from writing_quality import quality_reason, document_facts

FORMAT = {'type': 'object', 'properties': {'text': {'type': 'string'}},
          'required': ['text'], 'additionalProperties': False}
TERMINATOR = re.compile(r'[.!?。]')
ENDING = re.compile(r'(?:다|요|음|함|임|됨|람|기|것)\s*[.!?。]$')
BOILERPLATE = ('신청사유는다음과같습니다', '이의신청서를작성합니다', '아래와같이', '다음과같이')

SYSTEM = (
    'You help write Korean official form documents. Return JSON {"text": ...}. '
    'If "fragment" is not empty: return ONLY the words that come right after the fragment and finish that '
    'sentence with a period (do not repeat the fragment). If "fragment" is empty: return ONE new sentence that '
    'naturally follows "previous". Formal written Korean ending in 합니다/습니다/입니다. One sentence only, at most '
    '50 Korean characters. Use only facts already written; never invent numbers, dates, names, organisations or '
    'test results. Do not repeat what "previous" already says. Korean only. No brackets, quotes or lists. '
    'Write the content itself, never instructions about the form (not "...을 작성합니다/추가합니다"). '
    '"place_in_original_form" is the label, row header and guidance printed where the writer is typing: '
    'the sentence must be an answer for exactly that place, not for another part of the form. '
    'Example: fragment="평가 결과에 이의가 있어 " -> {"text":"재검토를 요청합니다."} '
    'Example: previous="현장 설비의 노후화가 확인되었습니다.", fragment="" -> '
    '{"text":"설비 교체 계획을 수립할 예정입니다."}'
)
EXAMPLES = ('설비 교체 계획을 수립할 예정입니다.',)
# Words that open a NEW sentence; a mid-sentence continuation must not start with them.
OPENERS = ('이에', '따라서', '또한', '이로', '그러나', '하지만', '본 ', '이 ', '해당', '그리고', '특히')
META = re.compile(r'(?:작성|기재|입력|추가|기입|명시)(?:합니다|하겠습니다|하십시오|하세요|바랍니다)')
# A continuation that starts with one of these attaches to the previous word (no space).
ATTACH = tuple('은는이가을를에의로와과도만며고서여어아지게던든면니다요')


def compact(text):
    return re.sub(r'\s+', '', text or '')


def split(prefix):
    """Return (previous finished text, current unfinished fragment)."""
    match = re.search(r'(?:^|[.!?。])([^.!?。]*)$', prefix)
    fragment = match[1] if match else prefix
    previous = prefix[:len(prefix) - len(fragment)]
    return previous, fragment.lstrip()


def first_sentence(text):
    match = TERMINATOR.search(text)
    return text[:match.end()] if match else text


def _strip_fragment(full, fragment):
    """Suffix after the fragment, tolerant to whitespace differences; None if not a continuation."""
    want = compact(fragment)
    if not want:
        return full
    seen = ''
    for index, char in enumerate(full):
        if not char.isspace():
            seen += char
        if seen == want:
            return full[index + 1:]
        if not want.startswith(seen):
            return None
    return None


def valid(suffix, prefix, field, template, document=''):
    text = compact(suffix)
    if len(text) < 3 or len(suffix) > 90 or not re.search('[가-힣]', suffix):
        return 'too short / not Korean'
    if re.search(r'[一-鿿\r\n"\'“”‘’()\[\]{}<>]', suffix):
        return 'bracket / hanja / newline'
    if not ENDING.search(suffix.strip()):
        return 'no formal sentence ending'
    if any(b in compact(prefix + suffix) for b in BOILERPLATE):
        return 'boilerplate'
    if any(compact(e) in text for e in EXAMPLES):
        return 'copied prompt example'
    if META.search(suffix):
        return 'instruction about the form, not content'
    label = re.sub(r'^[\d.\s)]+', '', field or '')
    if len(compact(label)) >= 2 and compact(label) in text and compact(label) not in compact(prefix):
        return 'talks about the field name'
    known = prefix + ' ' + document
    if any(n not in known for n in re.findall(r'\d+', suffix)):
        return 'new number'
    # Re-using a term of the form ("공공성 및 혁신성 평가") is fine; copying a sentence is not.
    own = compact(prefix)
    if any(text[i:i + 8] in own for i in range(max(0, len(text) - 7))):
        return 'repeats the writer\'s own text'
    whole = compact(document)
    if any(text[i:i + 16] in whole for i in range(max(0, len(text) - 15))):
        return 'copies a sentence of the document'
    grams = {text[i:i + 2] for i in range(len(text) - 1)}
    last = compact(split(prefix)[0])[-80:]
    if grams and len(grams & {last[i:i + 2] for i in range(len(last) - 1)}) / len(grams) > .55:
        return 'paraphrases previous sentence'
    # Actions the writer never mentioned (attach / submit / prepare ...) are not suggested.
    for verb in ('첨부', '제출', '준비', '방문', '송부', '제공'):
        if verb in suffix and verb not in known:
            return 'adds unmentioned action: ' + verb
    reason = quality_reason(suffix, field or '내용', template, known) if field else ''
    if reason:
        return 'quality: ' + reason[:30]
    return ''


def place_texts(position, field=''):
    """Original texts printed at the caret's place in the source form (from the HWPX XML)."""
    position = position or {}
    texts = [position.get(k, '') for k in ('row', 'section', 'field', 'guide')]
    return [t for t in dict.fromkeys(t.strip() for t in texts + [field or '']) if t]


def candidates(engine, prefix, field, template, facts=None, n=4, position=None):
    from app_core import MODEL
    previous, fragment = split(prefix)
    position = position or {}
    # Where the caret is in the ORIGINAL form: section / row header, field label and the
    # guidance printed there. The model must write content for exactly that place.
    place = {k: position[k] for k in ('title', 'row', 'section', 'field', 'guide') if position.get(k)}
    payload = {'form': template or '', 'field': field or '', 'place_in_original_form': place,
               'previous': previous.strip()[-300:],
               'fragment': fragment, 'known_values': document_facts(facts or {})}
    out = []
    for temperature in (0.0, 0.5, 0.8, 1.0)[:n]:
        response = engine.post('generate', {
            'model': MODEL, 'stream': False, 'keep_alive': '10m', 'format': FORMAT, 'system': SYSTEM,
            'prompt': json.dumps(payload, ensure_ascii=False),
            'options': {'temperature': temperature, 'num_predict': 96, 'num_ctx': 4096,
                        'seed': 7 + int(temperature * 10)}}, 30)
        try:
            full = str(json.loads(response.get('response', '')).get('text', '')).strip()
        except (ValueError, TypeError, AttributeError):
            continue
        if fragment:
            echoed = _strip_fragment(full, fragment)
            suffix = first_sentence(echoed if echoed is not None else full).strip()
            head = compact(fragment)[:4]
            if echoed is None and head and compact(suffix).startswith(head):
                continue  # rewrote the sentence instead of continuing it
            if suffix.startswith(OPENERS):
                continue  # started a new sentence instead of finishing this one
            if prefix.endswith((' ', '\t', ' ')):
                pass
            elif prefix.endswith((',', '，', '·')) or not suffix.startswith(ATTACH):
                suffix = ' ' + suffix
        else:
            suffix = first_sentence(full.strip())
            if previous and not prefix.endswith((' ', '\t')):
                suffix = ' ' + suffix
        if suffix.strip() and suffix not in out:
            out.append(suffix)
    return out


def suggest(engine, prefix, field='', template='', facts=None, scorer=None, source=None, debug=False,
            position=None, flow=None):
    """Return (suffix to insert at the caret, info)."""
    facts = facts or {}
    position = position or {}
    previous, fragment = split(prefix)
    if len(compact(prefix)) < 4 or (not fragment and not previous.strip()):
        result = ('', {'skip': 'too little text'})
        return result if debug else result[0]
    if compact(prefix).rstrip(':：') == compact(field):
        result = ('', {'skip': 'label only'})
        return result if debug else result[0]
    # Names, addresses, numbers, dates... are never continued with prose.
    kind = position.get('kind') or ''
    if kind and kind != 'narrative':
        result = ('', {'skip': 'not a prose field: ' + kind})
        return result if debug else result[0]
    document = facts.get('_document_text', '')
    pool, rejected, weak = [], {}, set()
    for suffix in candidates(engine, prefix, field, template, facts, position=position):
        reason = valid(suffix, prefix, field, template, document)
        if not reason and flow is not None and len(compact(previous)) >= 8:
            # The same flow check as the live review: the suggested sentence must follow
            # the sentences already written (no contradiction, drift or vague filler).
            sentence = (fragment + suffix) if fragment else suffix.strip()
            try:
                judged = flow.judge_now((template, field, previous.strip()[-500:], sentence.strip()))
            except Exception:
                judged = 'natural'
            if judged in ('contradiction', 'unrelated'):
                reason = 'flow: ' + judged
            elif judged == 'weak':
                weak.add(suffix)
        if reason:
            rejected[suffix] = reason
        else:
            pool.append(suffix)
    best, scores = '', {}
    if pool:
        if scorer is not None:
            for suffix in pool:
                sentence = (fragment + suffix) if fragment else suffix.strip()
                try:
                    result = scorer.score(source, template, field, sentence)
                    scores[suffix] = result['score'] if result else 0.0
                except Exception:
                    scores[suffix] = 0.0
            # Closeness to the original text at the caret's place (label, guidance, heading).
            sentences = [(fragment + s) if fragment else s.strip() for s in pool]
            try:
                near = dict(zip(pool, scorer.similarity(place_texts(position, field), sentences)))
            except Exception:
                near = {}
            # The greedy (temperature 0) candidate invents least; prefer it unless clearly worse.
            greedy = pool[0]
            rank = lambda s: (scores.get(s, 0.0) + 0.5 * near.get(s, 0.0) + (0.05 if s == greedy else 0.0)
                              - (0.1 if s in weak else 0.0))
            best = max(pool, key=rank)
            if scores.get(best, 0.0) < 0.12:  # would itself be judged unrelated (red)
                best = ''
            elif best in weak and scores.get(best, 0.0) < 0.18:  # vague and not clearly on topic
                best = ''
            scores = {s: scores.get(s, 0.0) + 0.5 * near.get(s, 0.0) for s in pool}
        else:
            best = pool[0]
    info = {'pool': pool, 'rejected': rejected, 'weak': sorted(weak),
            'scores': {k: round(v, 3) for k, v in scores.items()}}
    return (best, info) if debug else best
