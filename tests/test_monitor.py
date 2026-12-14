import unittest
import tempfile
from pathlib import Path
from monitor import parse_feed, update, render

SAMPLE = b'''<?xml version="1.0"?><rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:prism="http://prismstandard.org/namespaces/basic/2.0/"><channel><title>Fixture</title><item><title>Test &amp; example</title><link>https://pubmed.ncbi.nlm.nih.gov/12345678/</link><dc:creator>Test A</dc:creator><dc:creator>Test B</dc:creator><prism:publicationName>Example Journal</prism:publicationName><prism:doi>10.1000/example</prism:doi><pubDate>Wed, 02 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>'''

class Tests(unittest.TestCase):
    def test_parse(self):
        result = parse_feed(SAMPLE)['12345678']
        self.assertEqual(result['title'], 'Test & example')
        self.assertEqual(result['authors'], 'Test A; Test B')
        self.assertEqual(result['doi'], '10.1000/example')
    def test_invalid(self):
        for raw in [b'<html/>', b'<rss/>', b'<rss><channel><item><title>missing ID</title></item></channel></rss>']:
            with self.assertRaises(ValueError):
                parse_feed(raw)
    def test_empty(self):
        self.assertEqual(parse_feed(b'<rss><channel><title>Empty</title></channel></rss>'), {})
    def test_archive_and_render(self):
        state = {'records': {}}
        data = parse_feed(SAMPLE)
        update(state, data, '2026-12-01T00:00:00+00:00')
        update(state, data, '2026-12-03T00:00:00+00:00')
        update(state, {}, '2026-12-04T00:00:00+00:00')
        self.assertEqual(len(state['records']), 1)
        self.assertEqual(state['records']['12345678']['first_seen_utc'], '2026-12-01T00:00:00+00:00')
        self.assertEqual(state['records']['12345678']['last_seen_utc'], '2026-12-03T00:00:00+00:00')
        state.update(status='error', error='test outage')
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            render(state, site, '2026-12-12T00:00:00+00:00')
            self.assertNotIn('12345678', (site/'index.html').read_text())
            self.assertIn('12345678', (site/'recent30.html').read_text())
            self.assertIn('test outage', (site/'index.html').read_text())
            self.assertIn('12345678', (site/'publications.csv').read_text())

if __name__ == '__main__':
    unittest.main()
