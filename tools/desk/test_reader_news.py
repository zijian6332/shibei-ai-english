"""Reader regression checks. No network, database, or AI calls."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import offline
import reader


class NewsReaderTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=patch.object(offline.lib,'FRONT',Path(tmp.name))
        root.start()
        self.addCleanup(root.stop)
        self.item=dict(id='a'*24,url='https://www.testingcatalog.com/sample/',kind='资讯',
                       title='The real title',summary='This is the publisher’s short summary.')
        self.path=offline.path_for(self.item)
        self.path.parent.mkdir(parents=True)
        self.paragraphs=[
            f'This is example {n}. Robots 🤖 can now <strong>find</strong> a path. '
            'The model reports the results in a <a href="/notes">technical note</a>.'
            for n in range(7)]

    def snapshot(self,html):
        self.path.with_suffix('.html.gz').write_bytes(gzip.compress(
            ('<html><head><meta charset="utf-8"></head><body><article>'+html+
             '</article></body></html>').encode('utf8')))
        self.path.write_text('A cached article with many sentences. '*15,encoding='utf8')
        article=reader.reading(self.item)
        self.assertEqual(article['label'],'英文正文')
        lines=[]
        for block in article['blocks']:
            line=''.join(r.get('text','') for r in block['runs']).encode('utf-16-le')
            for a,b,index in block['spans']:
                self.assertEqual(index,len(lines))
                lines.append(line[2*a:2*b].decode('utf-16-le'))
        self.assertEqual(lines,article['rows'])
        return article

    def test_summary_and_title_when_no_public_article(self):
        self.assertEqual(reader.reading(self.item)['label'],'英文摘要')
        self.path.write_text('An introductory paragraph. '*30+'\nSubscribe to continue reading',encoding='utf8')
        self.assertEqual(reader.reading(self.item)['rows'],[self.item['summary']])
        self.item['summary']=''
        self.assertEqual(reader.reading(self.item)['label'],'英文标题')

    def test_cover_links_sentences(self):
        article=self.snapshot('<figure class="post-image"><img src="/cover.jpg" alt="Diagram"></figure>'+
                              ''.join('<p>'+p+'</p>' for p in self.paragraphs))
        runs=[r for b in article['blocks'] for r in b['runs']]
        self.assertIn('Robots 🤖 can now find a path.',article['rows'])
        self.assertIn('The model reports the results in a technical note.',article['rows'])
        self.assertEqual([r['image'] for r in runs if r.get('image')],['https://www.testingcatalog.com/cover.jpg'])
        self.assertIn('https://www.testingcatalog.com/notes',[r.get('href') for r in runs])

    def test_research_body(self):
        self.item['url']='https://research.google/blog/sample/'
        article=self.snapshot('<p>Irrelevant navigation.</p><div class="blog-detail-wrapper">'+
                              '<h2>What changed</h2>'+''.join('<p>'+p+'</p>' for p in self.paragraphs)+'</div>')
        self.assertNotIn('Irrelevant navigation.',article['rows'])
        self.assertIn('What changed',article['rows'])
        self.assertIn('h2',[b['kind'] for b in article['blocks']])

    def test_decoder_keeps_story_without_login_ads_or_related_posts(self):
        self.item['url']='https://the-decoder.com/sample/'
        article=self.snapshot(
            '<div class="entry-content"><h1>The real title</h1>'
            '<div><img class="w-full" src="/cover.jpg"></div>'
            '<section class="card-summary">Key Points</section>'
            '<div class="content-wrapper"><h2>What changed</h2>'+
            ''.join('<p>'+p+'</p>' for p in self.paragraphs[:3])+
            '<div class="mobile-view"><div class="ad-padding-wrapper">Ad goes here.</div></div>'
            '<figure><img src="/chart.png"><figcaption>Figure 1 shows the results.</figcaption></figure>'
            '<aside class="nl-box"><p>The Decoder newsletter</p></aside>'
            '<div class="decoder-ad-wrapper">Ad goes here.</div>'+
            ''.join('<p>'+p+'</p>' for p in self.paragraphs[3:])+
            '</div><div><p>Already a subscriber? Sign in</p><p>Related posts</p></div></div>')
        text=' '.join(article['rows'])
        for noise in ['The real title','Key Points','Ad goes here','newsletter','Sign in','Related posts']:
            self.assertNotIn(noise,text)
        self.assertIn('What changed',article['rows'])
        self.assertIn('Figure 1 shows the results.',article['rows'])
        self.assertIn('This is example 6.',article['rows'])
        runs=[r for b in article['blocks'] for r in b['runs']]
        self.assertEqual([r['image'] for r in runs if r.get('image')],
                         ['https://the-decoder.com/cover.jpg','https://the-decoder.com/chart.png'])
        self.assertIn('https://the-decoder.com/notes',[r.get('href') for r in runs])

    def test_unsupported_links(self):
        for bad in ('https://[','javascript:alert(1)','https://:pass@site.invalid','http://site.invalid'):
            self.assertEqual(reader.public(self.item['url'],bad),'')


if __name__=='__main__':
    unittest.main()
