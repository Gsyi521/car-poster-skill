#!/usr/bin/env python3
"""Search / download official logos from Wikimedia Commons (public API, no key).

  python3 scripts/fetch_commons.py search "Porsche Wortmarke"
  python3 scripts/fetch_commons.py get "File:Porsche Wortmarke.svg" assets/wordmark.svg

Always check the licence/trademark note on the file page; for a personal
wallpaper use it is normally fine.  Alternative sources: cdn.worldvectorlogo.com
(files like https://cdn.worldvectorlogo.com/logos/<brand>-<n>.svg), brand press kits.
"""
import sys, json, urllib.parse, urllib.request

UA = {'User-Agent': 'car-poster-skill/1.0 (design helper)'}
API = 'https://commons.wikimedia.org/w/api.php?'


def call(**kw):
    kw['format'] = 'json'
    req = urllib.request.Request(API + urllib.parse.urlencode(kw), headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=30))


def search(q, n=15):
    r = call(action='query', list='search', srsearch=q, srnamespace=6, srlimit=n)
    for x in r['query']['search']:
        print(x['title'])


def get(title, out):
    r = call(action='query', titles=title, prop='imageinfo', iiprop='url|size|mime')
    page = next(iter(r['query']['pages'].values()))
    url = page['imageinfo'][0]['url']
    req = urllib.request.Request(url, headers=UA)
    open(out, 'wb').write(urllib.request.urlopen(req, timeout=60).read())
    print('saved', out, page['imageinfo'][0].get('mime'), page['imageinfo'][0].get('width'), 'x', page['imageinfo'][0].get('height'))


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'search':
        search(' '.join(sys.argv[2:]))
    elif len(sys.argv) == 4 and sys.argv[1] == 'get':
        get(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
