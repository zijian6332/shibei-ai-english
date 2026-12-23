"""Offline writing shelf. Only an explicit save can enter a recommendation."""
from contextlib import closing
import hashlib
import heapq
import json
import re
import sqlite3
import sys
import time
import unicodedata

import memory


# Ordered by specificity. These are labels and search terms, never candidate sentences.
_INTENTS = {
    '说明研究局限': r'局限|不足|(?:已有|现有)(?:方法|工作)的问题|短板|限制|缺陷|欠缺|有待改进|忽视|忽略|遗漏|未能|尚未|空白|瓶颈|仍然?难|'
                      r'\b(?:limitations?|gaps?|shortcomings?|limited|primarily focus on|fails? to|still miss(?:es)?|lacks?|unable to|overlook\w*|remains? unclear)\b',
    '比较实验结果': r'对比|比较|基线|相比|对照|优于|相较|超越|两种方法.{0,12}(?:差异|区别)|\b(?:compar\w*|relative to|contrast|unlike|baselines?|outperform\w*|better than)\b',
    '介绍数据集': r'数据集|数据来源|语料|采集|收集数据|数据收集|构建数据|\b(?:datasets?|data sets?|corpus|corpora|collect(?:ed|ing)? data)\b',
    '说明问题的影响': r'导致|引起|后果|造成|影响|因果|\b(?:caus(?:e[sd]?|ing)|consequences?|impacts?|lead[s]? to|result[s]? in)\b',
    '提出研究方法': r'提出|引出方法|介绍.{0,4}(?:方法|算法|方案)|解决方法|解决方案|研究思路|\b(?:propos\w*|we (?:study|introduce|present|develop|design|use))\b',
    '概括两项改进': r'(?:两个|两项|两方面|二者|同时|双双).{0,16}(?:改进|提高|提升|改善|增强)|(?:改进|提高|提升|改善|增强).{0,12}(?:两个|两项|两方面)|'
                       r'\b(?:improve\w*|enhance\w*|increase\w*) both\b',
    '展望未来工作': r'未来|今后|后续工作|展望|下一步|\b(?:future (?:work|research|direction[s]?)|we plan to)\b',
    '说明研究动机': r'研究动机|研究目的|研究目标|为什么要做|研究背景|为此|\b(?:motivated by|motivation|aims? to|our goal|goal of this|to this end|to address)\b',
    '总结主要贡献': r'贡献|创新点|\b(?:contribution[s]?|our main finding[s]?)\b',
    '介绍相关工作': r'相关工作|文献综述|以往研究|\b(?:related work|prior (?:work|studies)|previous (?:studies|research|work))\b',
    '说明实验设置': r'实验设置|实验设计|实验条件|实验环境|\b(?:experimental setup|we (?:train|evaluate|conduct|test))\b',
    '概括实验结果': r'结果|发现|效果|提升|改进|提高|性能|改善|实证|表明|证明|\b(?:results?|findings?|improv\w*|performance|shows?|demonstrat\w*|we find|achieves?)\b',
    '先让步再转折': r'虽然|尽管|让步|转折|\b(?:although|despite|even though|while|however)\b',
}
_RULES = {label: re.compile(expr, re.I) for label, expr in _INTENTS.items()}

# Replace only spans of the selected text, keeping all other words in their source order.
# Leave pattern empty when no construction is recognised.
_SLOTS = [
    (r'(?:relative to|compared (?:with|to)) (.+?), we find that (.+?) improves (.+?) in terms of (.+?) and (.+)',
     ('基线方法', '方法', '评估任务', '指标 A', '指标 B')),
    (r'(?:relative to|compared (?:with|to)|unlike|in contrast to) (.+?), (.+)', ('对比对象', '主要差异')),
    (r'we compare (.+?) (?:with|to|against) (.+)', ('方法 A', '方法 B')),
    (r'(.+?) outperforms? (.+?) by (.+)', ('方法', '基线', '提升幅度')),
    (r'we (?:show|demonstrate|find) that (.+?) (?:can )?(?:improve|enhance|increase)s? both (.+?) and (.+)',
     ('方法', '任务 A', '任务 B')),
    (r'(.+?) (?:can )?(?:improve|enhance|increase)s? both (.+?) and (.+)', ('方法', '指标 A', '指标 B')),
    (r'(?:to this end, )?we (?:collect|build|construct|introduce) two [^:]*datasets?: (.+),? and (.+)',
     ('数据集 A', '数据集 B')),
    (r'(?:to this end, )?we (?:collect|build|construct) (.+?) from (.+)', ('数据', '来源')),
    (r'(?:to this end, )?we (?:collect|build|construct) (.+?) for (.+)', ('数据', '用途')),
    (r'(?:to this end, )?we (?:introduce|collect|build|construct|present) (.+?\bdatasets?\b.*)', ('数据集',)),
    (r'(?:while|although|even though) (.+?), (.+?) (?:primarily|mainly) focus(?:es)? on (.+)',
     ('现状', '现有方法', '关注点')),
    (r'(?:while|although|even though|despite) (.+?), (.+)', ('让步内容', '主要观点')),
    (r'this (.+?) can cause (.+?) to (.+)', ('问题', '对象', '后果')),
    (r'we (?:study|propose|present|introduce|develop|design) (.+?), (?:a|an) (.+?) (?:where|in which|that) (.+)',
     ('方法', '类型', '具体做法')),
    (r'(?:to this end, )?we (?:propose|present|introduce|develop|design|use) (.+?) (?:to|for) (.+)',
     ('方法', '目的')),
    (r'(?:to this end, )?we (?:propose|present|introduce|develop|design) (.+)', ('方法或贡献',)),
    (r'to (?:address|overcome|tackle|solve) (.+?), we (?:propose|introduce|present|develop|design) (.+)',
     ('问题', '方法')),
    (r'(?:we aim to|our goal is to|the goal of this (?:paper|work|study) is to) (.+)', ('研究目标',)),
    (r'(?:we (?:find|show|demonstrate|observe)|(?:our |the )?(?:(?:experimental|empirical) )?results (?:show|indicate|suggest)) that (.+)',
     ('主要发现',)),
    (r'(.+?) achieves? (.+?) on (.+)', ('方法', '结果', '评测任务')),
    (r'in future work, we (?:plan to|will) (.+)', ('后续方向',)),
    (r'we leave (.+) for future work', ('后续方向',)),
]
_TEMPLATE_RULES = [(re.compile(expr, re.I), labels) for expr, labels in _SLOTS]
_SLOT = re.compile(r'\[(?![\d,\s–-]+\])[^][]+\]|【[^【】]+】')


def _clean(value, limit):
    if not isinstance(value, str) or len(value.strip()) > limit or '\0' in value:
        raise ValueError(f'请填写不超过 {limit} 字的文字。')
    return value.strip()


def _original(d):
    text = _clean(d.get('text', ''), 2600)
    if not text and not d.get('id'):
        text = _clean(d.get('pattern', ''), 1300)
    if not text:
        raise ValueError('请填写原句或句型。')
    return text


def _compact(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split())


def _intent(text):
    return next((name for name, rule in _RULES.items() if rule.search(text)), '')


def _template(text):
    if _SLOT.search(text):
        return text if len(text) <= 1300 else ''
    line = ' '.join(text.split())
    body = line.rstrip('.?!。！？')
    for rule, labels in _TEMPLATE_RULES:
        match = rule.fullmatch(body)
        if match:
            for i in range(len(labels), 0, -1):
                line = line[:match.start(i)] + '[' + labels[i-1] + ']' + line[match.end(i):]
            return line if len(line) <= 1300 else ''
    return ''


def _preview(text):
    return dict(intent=_intent(_SLOT.sub(' ', text)), pattern=_template(text))


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def _location(d):
    source_id = _clean(d.get('id') or '', 240)
    if not source_id:
        return dict(id='', page=None, start=0)
    page = d.get('page')
    if page is not None and (type(page) is not int or page < 1):
        raise ValueError('原文页码无效。')
    start = d.get('start') or 0
    if type(start) not in (int, float) or not 0 <= start <= sys.float_info.max:
        raise ValueError('原文时间无效。')
    return dict(id=source_id, page=page, start=start)


def _source(d, item):
    loc = _location(d)
    if not loc['id']:
        return dict(loc, title=_clean(d.get('source', ''), 240), locator={})
    if not item or item.get('id', loc['id']) != loc['id']:
        raise ValueError('找不到这条原文的出处。')
    if loc['page'] and item.get('pages') and loc['page'] > item['pages']:
        raise ValueError('页码超出范围。')
    locator = d.get('locator') or {}
    if not isinstance(locator, dict) or len(_dump(locator)) > 4500:
        raise ValueError('原句位置信息过长')
    return dict(loc, title=item['title'], locator=locator)


def _key(d, text):
    # A new selection range or a different path into the same page must not duplicate a quote.
    identity = [d['id'], d['page'], float(d['start']), _compact(text)]
    return hashlib.sha256(_dump(identity).encode()).hexdigest()


def _row(r):
    return dict(key=r['key'], src=json.loads(r['src']), text=r['text'], pattern=r['pattern'],
                intent=r['intent'], created=r['created'], updated=r['updated'])


def _status(c, key):
    row = c.execute('SELECT * FROM writing_patterns WHERE key=?', (key,)).fetchone()
    count = c.execute('SELECT count(*) FROM writing_patterns').fetchone()[0]
    return dict(saved=bool(row), key=key, row=_row(row) if row else None, total=count)


def _save(c, d, item):
    text = _original(d)
    src = _source(d, item)
    key = _key(src, text)
    suggested = _preview(text)
    pattern = _clean(d.get('pattern', suggested['pattern']), 1300)
    intent = _clean(d.get('intent', suggested['intent']), 70)
    now = time.time()
    cursor = c.execute('''INSERT INTO writing_patterns(key,src,text,intent,pattern,created,updated)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(key) DO NOTHING''',
        (key, _dump(src), text, intent, pattern, now, now))
    return dict(_status(c, key), existing=cursor.rowcount == 0)


def _update(c, d, key):
    row = _status(c, key)['row']
    if not row:
        raise ValueError('已取消收藏，无法修改。')
    src = row['src']
    if not src['id'] and 'source' in d:
        src['title'] = _clean(d['source'], 240)
    c.execute('UPDATE writing_patterns SET src=?,intent=?,pattern=?,updated=? WHERE key=?',
              (_dump(src), _clean(d.get('intent', row['intent']), 70),
               _clean(d.get('pattern', row['pattern']), 1300), time.time(), key))
    return _status(c, key)


_STOP_EN = set('a an the this to of in on for with by as we that is and or which are it at from can our these about i want would like sentence sentences how write'.split())
_STOP_ZH = set('表达 介绍 说明 想要 如何 研究 一个 想写 我们 写作 我的 句子 一下 描述 论文 引出 想表 我想 方法'.split())


def _keywords(q):
    english = set(re.findall('[a-z0-9]+', q)) - _STOP_EN
    chinese = {word[i-1:i+1] for word in re.findall('[一-鿿]+', q) for i in range(1, len(word))}
    return english, chinese - _STOP_ZH


def _rank(q, terms, intent, row):
    label = _compact(row['intent']).casefold()
    text = _compact(row['text']).casefold()
    pattern = _compact(row['pattern']).casefold()
    if q in (label, text, pattern):
        return 200
    # Never promote a source title or a generic placeholder as evidence of an intended use.
    body = _SLOT.sub(' ', text + ' ' + pattern)
    score = 0
    if intent:
        if label == intent:
            score += 40
        elif _RULES[intent].search(label + ' ' + body):
            score += 20
        else:
            return 0
    if label and len(q) > 1 and (label in q or q in label):
        score += 15
    en, zh = terms
    if en:
        hits = en.intersection(re.findall('[a-z0-9]+', label + ' ' + body))
        score += 7 * len(hits)
        if len(en) > 1 and q in body:
            score += 15
    if zh:
        score += sum(6 if pair in label else 2 if pair in body else 0 for pair in zh)
    return score


def _browse(c, d):
    q = _compact(_clean(d.get('q', ''), 160)).casefold()
    total = c.execute('SELECT count(*) FROM writing_patterns').fetchone()[0]
    query = 'SELECT * FROM writing_patterns ORDER BY updated DESC, rowid DESC'
    if d['op'] == 'recommend':
        if not q or not total:
            return dict(total=total, rows=[])
        terms = _keywords(q)
        intent = _intent(q)
        # Re-read this shelf on every query. No index of paper text, grammar cards or word contexts.
        scored = ((_rank(q, terms, intent, row), row) for row in c.execute(query))
        best = heapq.nlargest(3, (pair for pair in scored if pair[0]), key=lambda pair: pair[0])
        return dict(total=total, rows=[_row(row) for _, row in best])
    offset, limit = d.get('offset', 0), d.get('limit', 100)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('请检查分页范围。')
    if not q:
        rows = c.execute(query+' LIMIT ? OFFSET ?', (limit, min(offset, total)))
        return dict(total=total, matched=total, rows=[_row(r) for r in rows])
    matches = [row for row in map(_row, c.execute(query))
               if any(q in _compact(field).casefold() for field in
                      (row['intent'], row['pattern'], row['text'], row['src']['title']))]
    return dict(total=total, matched=len(matches), rows=matches[offset:offset+limit])


def dispatch(d, item=None):
    op = d.get('op')
    if op == 'preview':
        return _preview(_original(d))
    with closing(sqlite3.connect(memory.DB, timeout=12)) as c, c:
        c.row_factory = sqlite3.Row
        c.execute('''CREATE TABLE IF NOT EXISTS writing_patterns(
            key TEXT PRIMARY KEY, src TEXT NOT NULL, text TEXT NOT NULL, intent TEXT NOT NULL,
            pattern TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL)''')
        c.execute('BEGIN IMMEDIATE' if op in ('save', 'remove', 'update') else 'BEGIN')
        if op == 'save':
            return _save(c, d, item)
        if op in ('recommend', 'browse'):
            return _browse(c, d)
        key = _clean(d.get('key') or '', 64)
        if op == 'status':
            if not key and (d.get('text') or d.get('pattern')):
                key = _key(_location(d), _original(d))
            return _status(c, key)
        if not key:
            raise ValueError('请选择已收藏的句子或句型。')
        if op == 'remove':
            c.execute('DELETE FROM writing_patterns WHERE key=?', (key,))
            return _status(c, key)
        if op == 'update':
            return _update(c, d, key)
        raise ValueError('未知的句型操作。')
