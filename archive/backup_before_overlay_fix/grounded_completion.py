"""Source-exact continuation from approved answer examples, never free generation."""
import re
from writing_quality import quality_reason

def compact(text):return re.sub(r'\s+','',text)

def complete_from_examples(prefix,field,template,facts,examples):
    if not field or not template:return '',[]
    context=(facts or {}).get('_document_text',prefix)
    # The printed field label is not a user's answer prefix.
    anchor=prefix
    if compact(anchor)==compact(field):anchor=''
    matches=[]
    for example in examples:
        if example.get('approved') is not True or example.get('reusable_without_case_facts') is not True:continue
        if example.get('field')!=field or example.get('template')!=template:continue
        if not example.get('source_file') or not example.get('source_sha256'):continue
        full=example.get('text','').strip()
        if not full or len(full)>1000:continue
        if quality_reason(full,field,template):continue
        if anchor:
            if not full.startswith(anchor):continue
            suffix=full[len(anchor):]
        else:suffix=full
        if not suffix.strip():continue
        if compact(full) in compact(context) or compact(suffix) in compact(context):continue
        # Case-specific amounts/dates cannot be copied from another application.
        known=set(re.findall(r'\d+',prefix+str(facts or {})))
        if any(n not in known for n in re.findall(r'\d+',suffix)):continue
        matches.append((suffix,example))
    if not matches:return '',[]
    # Ambiguous unrelated endings require more user input, not an arbitrary choice.
    unique={s for s,e in matches}
    if len(unique)!=1:return '',[]
    suffix,example=matches[0]
    refs=[{'title':example.get('source_title','확인된 작성 사례'),
           'text':example['text'],'source_url':example.get('source_url',''),
           'source_file':example['source_file'],'source_sha256':example['source_sha256'],
           'example_id':example.get('id','')}]
    if not anchor and prefix.strip():suffix='\r\n'+suffix
    return suffix[:200],refs
