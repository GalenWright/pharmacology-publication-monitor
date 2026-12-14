#!/usr/bin/env python3
"""Mirror PubMed RSS citation metadata; Python standard library only."""
import argparse
import csv
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
FIELDS = ['pmid', 'title', 'authors', 'journal', 'doi', 'rss_date', 'first_seen_utc', 'last_seen_utc', 'pubmed_url']


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def local(tag):
    return tag.rsplit('}', 1)[-1].lower()


def values(node, *names):
    return [' '.join(''.join(x.itertext()).split()) for x in node if local(x.tag) in names and ''.join(x.itertext()).strip()]


def first(node, *names):
    return next(iter(values(node, *names)), '')


def parse_feed(raw):
    root = ET.fromstring(raw)
    if local(root.tag) not in ('rss', 'rdf'):
        raise ValueError('Response is not RSS XML')
    channel = next((x for x in root if local(x.tag) == 'channel'), None)
    if channel is None:
        raise ValueError('RSS channel missing')
    items = [x for x in root.iter() if local(x.tag) == 'item']
    records = {}
    for item in items:
        pmid = ''
        for value in values(item, 'pmid', 'link', 'guid', 'identifier'):
            match = re.search(r'(?:pubmed\.ncbi\.nlm\.nih\.gov/|ncbi\.nlm\.nih\.gov/pubmed/|pubmed:|pmid:\s*)(\d+)(?:\D|$)', value, re.I)
            if match:
                pmid = match.group(1)
                break
            if value.isdigit():
                pmid = value
                break
        title = html.unescape(first(item, 'title'))
        if not pmid or not title:
            raise ValueError('RSS item lacks recognizable PMID or title; refusing partial import')
        creators = values(item, 'creator', 'author')
        doi = first(item, 'doi')
        if not doi:
            for value in values(item, 'identifier'):
                match = re.search(r'(10\.\d{4,9}/\S+)', value)
                if match:
                    doi = match.group(1)
                    break
        records[pmid] = dict(pmid=pmid, title=title, authors='; '.join(creators),
                             journal=first(item, 'publicationname', 'journal', 'source'),
                             doi=doi, rss_date=first(item, 'pubdate', 'date', 'publicationdate'),
                             pubmed_url=f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/')
    return records


def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent': 'PharmacologyPublicationMonitor/1.0', 'Accept': 'application/rss+xml, application/xml, text/xml'})
            with urlopen(req, timeout=45) as response:
                raw = response.read(20_000_001)
            if len(raw) > 20_000_000:
                raise ValueError('RSS response exceeds size limit')
            return parse_feed(raw)
        except Exception as exc:
            print(f'Attempt {attempt+1}/3 failed: {type(exc).__name__}: {exc}', flush=True)
            if attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))


def update(state, incoming, now):
    for pmid, record in incoming.items():
        prior = state['records'].get(pmid, {})
        merged = dict(prior)
        merged.update({k: v for k, v in record.items() if v or k not in prior})
        merged['first_seen_utc'] = prior.get('first_seen_utc', now)
        merged['last_seen_utc'] = now
        state['records'][pmid] = merged
    state.update(last_attempt_utc=now, last_success_utc=now, status='success',
                 last_feed_count=len(incoming), error='')
    return state


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def render(state, site, now):
    site.mkdir(parents=True, exist_ok=True)
    records = sorted(state['records'].values(), key=lambda r: (r['first_seen_utc'], r['pmid']), reverse=True)
    status = {k: v for k, v in state.items() if k != 'records'}
    status['archive_count'] = len(records)
    save_json(site / 'status.json', status)
    save_json(site / 'publications.json', {'status': status, 'records': records})
    with (site / 'publications.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)
    e = lambda x: html.escape(str(x), quote=True)
    current = datetime.fromisoformat(now)
    note = ('Discovery mirror only. First-seen and RSS dates are not verified online publication dates. '
            'Author roles and publisher release dates require independent verification. '
            'The initial import records when the mirror first observed articles, not when PubMed indexed them. '
            'A successful empty feed is not evidence that no qualifying papers exist.')
    summary = (f"Fetch status: {status['status']} | Last attempt (UTC): {status.get('last_attempt_utc') or 'never'} | "
               f"Last successful retrieval (UTC): {status.get('last_success_utc') or 'never'} | "
               f"Items in last successful feed: {status.get('last_feed_count', 'unknown')} | Archive: {len(records)}")
    if status.get('error'):
        summary += ' | Error: ' + status['error']
    nav = '<nav><a href="index.html">Last 7 days</a> · <a href="recent30.html">Last 30 days</a> · <a href="recent90.html">Last 90 days</a> · <a href="publications.json">JSON archive</a> · <a href="publications.csv">CSV archive</a> · <a href="status.json">Status JSON</a> · <a href="recent30.txt">Plain text (30 days)</a></nav>'
    for days, name in [(7, 'index.html'), (30, 'recent30.html'), (90, 'recent90.html')]:
        subset = [r for r in records if datetime.fromisoformat(r['first_seen_utc']) >= current-timedelta(days=days)]
        articles = []
        lines = [f'PubMed discovery mirror — first seen in last {days} days', summary, note, f'Records: {len(subset)}', '']
        for r in subset:
            meta = ' | '.join(f'{label}: {r.get(key) or "not supplied"}' for key, label in [('pmid','PMID'),('authors','Authors'),('journal','Journal'),('doi','DOI'),('rss_date','RSS date (unverified)'),('first_seen_utc','First seen UTC'),('last_seen_utc','Last seen UTC')])
            articles.append(f'<article><h2><a href="{e(r["pubmed_url"])}">{e(r["title"])}</a></h2><p>{e(meta)}</p></article>')
            lines.extend([r['title'], meta, r['pubmed_url'], ''])
        page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pharmacology publication monitor – {days} days</title><style>body{{font:16px/1.55 system-ui,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#172b3a;background:#fff}}h1{{font-size:2rem}}h2{{font-size:1.05rem;margin-bottom:.3rem}}a{{color:#145b83}}article{{border-top:1px solid #dce3e7;padding:.65rem 0}}article p{{font-size:.9rem;color:#344957;margin:.2rem 0}}.status{{border-left:4px solid #536d7d;padding:.8rem;background:#f2f5f7}}nav{{margin:1.2rem 0}}</style></head><body><h1>Pharmacology publication monitor</h1><p>Unofficial PubMed RSS discovery mirror</p><p class="status">{e(summary)}</p><p>{e(note)}</p>{nav}<h2>First seen in the last {days} days · {len(subset)} records</h2>{''.join(articles) or '<p>No records in this view. Check retrieval status above.</p>'}</body></html>'''
        (site / name).write_text(page, encoding='utf-8')
        (site / name.replace('.html', '.txt')).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=ROOT/'data'/'state.json')
    parser.add_argument('--site', type=Path, default=ROOT/'site')
    parser.add_argument('--fixture', type=Path, help='Test-only XML; requires explicit output directories')
    args = parser.parse_args()
    if args.fixture and (args.state.resolve() == ROOT/'data'/'state.json' or args.site.resolve() == ROOT/'site'):
        parser.error('Fixture requires separate --state and --site paths')
    state = json.loads(args.state.read_text()) if args.state.exists() else {'records': {}, 'last_success_utc': None}
    ok = True
    try:
        incoming = parse_feed(args.fixture.read_bytes()) if args.fixture else fetch((ROOT/'feed-url.txt').read_text().strip())
        update(state, incoming, stamp())
        if args.fixture:
            state['status'] = 'test fixture — not a live feed'
    except Exception as exc:
        ok = False
        state.update(status='error', last_attempt_utc=stamp(), error=f'{type(exc).__name__}: {exc}')
    save_json(args.state, state)
    render(state, args.site, stamp())
    print(f"Status: {state['status']}; archive: {len(state['records'])}; last success: {state.get('last_success_utc')}")
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
