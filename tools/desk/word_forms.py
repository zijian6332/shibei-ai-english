"""Resolve a clicked English form locally, in its original sentence."""
from functools import lru_cache
import re
import threading

from lemminflect import getAllLemmas, getLemma

import library as lib

_MODEL = 'averaged_perceptron_tagger_eng'
_DATA = lib.ROOT / 'config/nltk_data'
_TOKEN = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*|\d+(?:\.\d+)*|[^\w\s]")
_LOAD = threading.Lock()


@lru_cache(maxsize=1)
def _tagger():
    # A fresh installation can still use the offline inflection dictionary
    # before the optional sentence tagger is installed.
    if not (_DATA/'taggers'/_MODEL).is_dir():
        return None
    try:
        import nltk
        if str(_DATA) not in nltk.data.path:
            nltk.data.path.insert(0,str(_DATA))
        return nltk.tag.PerceptronTagger()
    except (ImportError,LookupError,OSError,ValueError):
        return None


@lru_cache(maxsize=48)
def _tags(text):
    with _LOAD:
        tagger=_tagger()
    tokens=[m[0] for m in _TOKEN.finditer(text)]
    return tagger.tag(tokens) if tagger else [(t,'') for t in tokens]


def _context(text,word,occurrence):
    if not text:
        return '', '', '', ''
    tokens=_tags(text)
    for i,(token,tag) in enumerate(tokens):
        if token.casefold()!=word:
            continue
        occurrence-=1
        if occurrence==0:
            prev=tokens[i-1][0].casefold() if i else ''
            following,after=tokens[i+1] if i+1<len(tokens) else ('','')
            return tag,prev,following.casefold(),after
    return '', '', '', ''


def suggested_pos(raw,text,occurrence=1):
    """A local hint for sorting dictionary candidates, never a saved judgment."""
    tag,_,_,_=_context(text,raw.casefold(),occurrence)
    return {'V':'v.','J':'adj.','N':'n.','R':'adv.'}.get(tag[:1],'')


def base_form(raw,text='',occurrence=1,*,positions=()):
    """One pass only: a plural noun ending in -ings must not become a verb."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z'’-]*",raw):
        return raw
    if re.fullmatch(r'[A-Z]{2,}s',raw):
        return raw[:-1] # LLMs, GPUs
    if raw.isupper() or any(c.isupper() for c in raw[1:]):
        return raw
    word=raw.casefold()
    if "'" in word or "’" in word:
        return raw
    forms=getAllLemmas(word)
    if forms and all(values==(word,) for values in forms.values()):
        return word
    tag,prev,following,after=_context(text,word,occurrence)
    if tag=='NNP' and raw.istitle() and not forms:
        return raw
    if word in {'data','species','series','news','physics','mathematics','statistics','thanks',
                'would','could','should','might','must','ought'}:
        return word
    if word in ('better','best','worse','worst'):
        if word in ('worse','worst'):
            return 'badly' if tag.startswith('RB') and prev not in _BE else 'bad'
        return 'well' if tag.startswith('RB') and prev not in _BE else 'good'
    if word=='axes' and tag.startswith('NN') and prev in {'both','coordinate','horizontal','vertical','two'}:
        return 'axis'
    if word=='leaves' and tag.startswith('NN'):
        return 'leaf'
    if word=='means' and prev in {'a','by','the','effective'}:
        return 'means'
    if word.endswith('ing'):
        # Contrast "training data" and "machine learning" with "is training".
        nominal='NOUN' in forms or 'n.' in positions
        # Sentence-initial gerunds can be tagged VBG even when they are
        # the subject. Disambiguate e.g. "Learning improves ..." locally.
        subject=not prev and (after in {'VBZ','VBD'} or
                              after=='NNS' and set(getAllLemmas(following))=={'VERB'})
        if nominal and prev not in _BE and (
                tag.startswith('NN') or subject or prev in {'machine','deep','reinforcement','transfer','language'}
                or after in {'','.',',',':','IN','CC'} and prev in {'at','of','in','for','the','a','during'}
                or following in {'data','dataset','datasets','set','sets','phase','time','process','rate','model','models','machine','machines','algorithm','algorithms'}):
            return word
        if not tag and nominal:
            return word
    if word.endswith(('ed','en','ing')) and tag.startswith('JJ') and ('adj.' in positions or 'ADJ' in forms):
        return word
    if forms:
        pos={'V':'VERB','N':'NOUN','J':'ADJ','R':'ADV'}.get(tag[:1])
        if pos in forms:
            return forms[pos][0]
        # When the sentence gives no useful hint, retain established standalone
        # nouns and adjectives before trying past tenses and other inflections.
        for kind in ('NOUN','ADJ','VERB','ADV','AUX'):
            if kind in forms:
                return forms[kind][0]
        return word
    # Unlisted technical terms. Leave names, compound adjectives and words with
    # an ambiguous final s alone unless the inflection is reasonably clear.
    if len(word)>3 and word.endswith('s') and not word.endswith(('ss','is','us','ics','ous','ness')):
        if tag in ('NNS','VBZ','NNPS') or not positions:
            return getLemma(word,'NOUN')[0]
    if word.endswith(('ed','ing')) and len(word)>5 and (tag.startswith('VB') or prev in _BE):
        return getLemma(word,'VERB')[0]
    return raw


_BE={'am','is','are','was','were','be','been','being'}


if __name__=='__main__':
    # Explicit initial setup only. Opening a word never downloads model files.
    import hashlib
    import io
    import zipfile
    import requests
    url='https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/taggers/'+_MODEL+'.zip'
    response=requests.get(url,timeout=30)
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest()!='6025f530624335c67d6547d44757b357b4e79bae030a0383e9887a92c1718f0b':
        raise ValueError('英文词性模型校验未通过')
    folder=_DATA/'taggers'/_MODEL
    folder.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        for suffix in ['weights','tagdict','classes']:
            name=f'{_MODEL}.{suffix}.json'
            (folder/name).write_bytes(archive.read(f'{_MODEL}/{name}'))
    print(folder)
