"""Corpus-derived word/phrase continuations, independent of example user sentences."""
import re
from collections import Counter,defaultdict

TOKEN=re.compile(r'[가-힣]{2,18}')
STOP=('작성','기재','제출','첨부','서식','붙임','별지','담당','신청인','대표자')

class LexicalCompleter:
    def __init__(self,texts):
        self.words=Counter();self.following=defaultdict(Counter);self.context=defaultdict(Counter)
        self.verb_stems=set()
        for text in texts:
            for line in str(text).splitlines():
                tokens=TOKEN.findall(line)
                for i,word in enumerate(tokens):
                    for ending in ('합니다','하였다','하였습니다','하고','하여','하는','하기','하면'):
                        if word.endswith(ending) and len(word)>len(ending):self.verb_stems.add(word[:-len(ending)]+'하')
                    if any(word.startswith(x) for x in STOP):continue
                    # Keep short vocabulary units; instructions and factual predicates are not phrases.
                    if word.endswith(('합니다','습니다','하십시오','하세요','한다','된다')):continue
                    self.words[word]+=1
                    self.context[word].update(tokens[max(0,i-3):i]+tokens[i+1:i+4])
                    if i+1<len(tokens):
                        nxt=tokens[i+1]
                        if len(nxt)<=10 and not any(x in nxt for x in STOP) and not nxt.endswith(('합니다','습니다','한다','된다','것')):
                            self.following[word][nxt]+=1

    def choices(self,prefix,field='',limit=4):
        if not prefix or prefix.rstrip().endswith(('.', '!', '?')):return []
        if prefix[-1].isspace():
            tokens=TOKEN.findall(prefix)
            if not tokens:return []
            result=[]
            for word,count in self.following[tokens[-1]].most_common(12):
                if re.search(r'(?:하였|되었|했|됐|였|았|었)',word):continue
                result.append({'mode':'append','remove':'','insert':word,'preview':prefix+word,'text':word,
                               'kind':'original','source':'original-corpus-vocabulary','complete_sentence':False,'adjacent_support':count})
                if len(result)>=limit:break
            return result
        match=re.search(r'([가-힣]+)$',prefix)
        if not match:return []
        last=match[1]
        if len(last)>10:return []
        endings=[]
        for stem in self.verb_stems:
            full=stem[:-1]+'합니다.'
            if last.startswith(stem[:-1]) and full.startswith(last) and len(last)>len(stem)-1 and len(last)<len(full):
                endings.append(self.item(prefix,full[len(last):]))
        if endings:return endings[:limit]
        if last in self.verb_stems:
            return [self.item(prefix,s) for s in ('여','고','기 위해','는 방안을')][:limit]
        terms=set(TOKEN.findall(prefix[:-len(last)]+' '+field));ranked=[]
        preceding=TOKEN.findall(prefix[:-len(last)])
        previous=preceding[-1] if preceding else ''
        for word,count in self.words.items():
            if not word.startswith(last):continue
            if word!=last:
                suffix=word[len(last):]
                score=count+3*sum(self.context[word][t] for t in terms)
                ranked.append((score+20*self.following[previous][word],suffix,word,self.following[previous][word]))
            else:
                for nxt,n in self.following[word].most_common(12):
                    if nxt in prefix:continue
                    ranked.append((n+sum(self.context[word][t] for t in terms),' '+nxt,word+' '+nxt,0))
        ranked.sort(key=lambda x:-x[0]);seen=set();result=[];chosen_words=[]
        for score,suffix,word,support in ranked:
            if re.search(r'(?:하였|되었|했|됐|였|았|었)',suffix) and not re.search(r'(?:하였|되었|했|됐|였|았|었)',prefix):continue
            if suffix in seen:continue
            if any(word.startswith(old) or old.startswith(word) for old in chosen_words):continue
            seen.add(suffix)
            chosen_words.append(word)
            result.append({'mode':'append','remove':'','insert':suffix,'preview':prefix+suffix,'text':suffix,
                           'kind':'original','source':'original-corpus-vocabulary','complete_sentence':False,'adjacent_support':support})
            if len(result)>=limit:break
        return result

    @staticmethod
    def item(prefix,suffix):
        return {'mode':'append','remove':'','insert':suffix,'preview':prefix+suffix,'text':suffix,
                'kind':'phrase','source':'corpus-derived-verb-stem','complete_sentence':False}
