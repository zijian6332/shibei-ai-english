"""Offline tests for the daily paper sources, never touch the user's library."""
import sqlite3
import unittest
from contextlib import closing

import frontier


def feed(address):
    return dict(id=41, source='A', series='AI', kind='博客', url=address)


def rss(links):
    entries = ''.join(f"""
        <item>
          <title>Release &amp; analysis</title>
          <pubDate>Wed, 02 Sep 2026 14:00:00 GMT</pubDate>
          <link>{url}</link>
          <description><![CDATA[<p>Headline.</p>]]></description>
          <content:encoded><![CDATA[<p>Opening   <b>paragraph</b>.</p><script>ignore</script>]]></content:encoded>
        </item>""" for url in links)
    return f"""<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
        <channel><title>Feed</title>{entries}</channel></rss>""".encode()


class DailyFeeds(unittest.TestCase):
    def test_fresh_install_preserves_custom_feed_and_unsubscribe(self):
        with closing(sqlite3.connect(':memory:')) as c:
            c.executescript("""
              CREATE TABLE feeds(id INTEGER PRIMARY KEY,source TEXT,series TEXT,kind TEXT,url TEXT UNIQUE);
              CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);
            """)
            c.execute("INSERT INTO feeds(source,url) VALUES(?,?)", ('Custom',frontier.GITHUB_AI))
            frontier.install(c)
            self.assertEqual(c.execute("SELECT source FROM feeds WHERE url=?", (frontier.GITHUB_AI,)).fetchone()[0], 'Custom')
            self.assertTrue(frontier.DAILY_URLS.issubset({r[0] for r in c.execute('SELECT url FROM feeds')}))
            c.execute("DELETE FROM feeds WHERE url=?", (frontier.GITHUB_AI,))
            frontier.install(c)
            self.assertFalse(c.execute("SELECT 1 FROM feeds WHERE url=?", (frontier.GITHUB_AI,)).fetchone())

    def test_github_only_publishes_ai_section_without_duplicate_fragments(self):
        good = 'https://blog.github.com/ai-and-ml/tool/'
        stories = frontier.custom(feed(frontier.GITHUB_AI),rss([
            'https://blog.github.com/git/release/',
            'https://blog.github.com/ai-and-ml/paper.pdf',
            'https://another.site/ai-and-ml/irrelevant/',
            good+'#part',good+'#section'
        ]))
        self.assertEqual(len(stories),1)
        row = stories[0]
        self.assertEqual(row['title'],'Release & analysis')
        self.assertEqual(row['url'], good)
        self.assertEqual(row['date'],'2026-09-02')
        self.assertTrue(row['front'])
        self.assertEqual(row['summary'],'Headline. Opening paragraph.')
        self.assertEqual(row['feed'],41)
        self.assertEqual(row['id'],frontier.lib.identity(good))

    def test_caps_backfill_and_leaves_other_feeds_unchanged(self):
        links = [f'https://www.testingcatalog.com/article{i}/' for i in range(20)]
        self.assertEqual(len(frontier.custom(feed('https://www.testingcatalog.com/rss/'), rss(links))),8)
        self.assertIsNone(frontier.custom(feed('https://example.org/rss/'),rss(links)))
        with self.assertRaises(ValueError):
            frontier.custom(feed(frontier.GITHUB_AI), b'<html>Not a feed</html>')

    def test_skip_undated_and_do_not_retimestamp_old_articles(self):
        atom = b"""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>Past</title><link href="https://simonwillison.net/post"/>
          <published>2026-06-12T18:01:00Z</published><updated>2026-06-15T18:01:00Z</updated></entry>
          <entry><title>Undated</title><link href="https://simonwillison.net/old"/></entry>
        </feed>"""
        stories = frontier.custom(feed('https://simonwillison.net/tags/llms.atom'), atom)
        self.assertEqual([x['date'] for x in stories], ['2026-06-12'])


if __name__ == '__main__':
    unittest.main()
