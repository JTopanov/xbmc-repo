# -*- coding: utf-8 -*-
"""
Shared helpers: HTTP access, JSON loading and reading the data that the
1tv.ru pages embed.

Since 2026 www.1tv.ru is a Next.js application.  The pages no longer carry
data-playlist-url attributes; instead every page embeds its data as
"React Server Components" (RSC) rows inside <script>self.__next_f.push(...)</script>
tags.  NextPageParser collects those rows and yields every JSON object in them,
so the section parsers can look for the objects they need (collections, show
lists, news releases) without depending on CSS class names.

Videos are still played from the legacy JSON playlists that the site's own
player uses: https://www.1tv.ru/video_materials.json?collection_id=...|news_id=...
"""

import json
import re
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = 'https://www.1tv.ru'
API_URL = 'https://api.1tv.ru'
STREAM_API_URL = 'https://stream.1tv.ru'
VIDEO_MATERIALS_URL = BASE_URL + '/video_materials.json'
LIVE_PLAYLIST_URL = STREAM_API_URL + '/api/playlist/1tvch-v1_as_array.json'

USER_AGENT = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')

_PUSH_PREFIX = 'self.__next_f.push('
_ROW_RE = re.compile(r'^[0-9a-f]+:')


class PageStructureError(Exception):
    """The expected element was not found: the site layout has probably changed."""


def absolute(link):
    """Make a site-relative or protocol-relative link absolute."""
    if link.startswith('//'):
        return 'https:' + link
    if link.startswith('http'):
        return link
    return BASE_URL + link


def site_path(link):
    """'/shows/x' for 'https://www.1tv.ru/shows/x?utm=1' (query and fragment removed)."""
    if link.startswith(BASE_URL):
        link = link[len(BASE_URL):]
    return link.split('?', 1)[0].split('#', 1)[0].rstrip('/') or '/'


def http_get(url, timeout=20):
    """Download a URL and return the raw bytes."""
    request = Request(url, headers={
        'User-Agent': USER_AGENT,
        'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.5',
        'Referer': BASE_URL + '/',
    })
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def load_json(url):
    """Download and decode a JSON document."""
    return json.loads(http_get(url).decode('utf-8'))


def load_playlist(url):
    """Download a video_materials.json playlist: always a list of dicts."""
    data = load_json(url)
    if not isinstance(data, list):
        raise PageStructureError('Unexpected playlist format at %s' % url)
    return [item for item in data if isinstance(item, dict)]


def collection_playlist_url(collection_id):
    return '%s?%s' % (VIDEO_MATERIALS_URL,
                      urlencode({'collection_id': collection_id, 'sort': 'none'}))


def news_playlist_url(news_id):
    return '%s?%s' % (VIDEO_MATERIALS_URL, urlencode({'news_id': news_id}))


def load_collection(collection_id):
    """The playable items of a collection (an empty list for non-video collections)."""
    return load_playlist(collection_playlist_url(collection_id))


def require_link(link, what):
    """Raise a clear error when a parser did not find the playlist link."""
    if not link:
        raise PageStructureError('No playlist link found for %s' % what)
    return link


def text(value):
    """A display string from RSC data ('$undefined' and other references -> '')."""
    if isinstance(value, str) and not value.startswith('$'):
        return value.replace('\xa0', ' ').strip()
    return ''


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


class NextPageParser(HTMLParser):
    """Collects the Next.js RSC data of a page; objects() yields every JSON dict in it."""

    def __init__(self):
        HTMLParser.__init__(self)
        self._in_script = False
        self._script = []
        self._chunks = []
        self._objects = None
        self._link_order = {}

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self._in_script = True
            self._script = []
        elif tag == 'a':
            href = dict(attrs).get('href')
            if href:
                self._link_order.setdefault(site_path(href), len(self._link_order))

    def handle_data(self, data):
        if self._in_script:
            self._script.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self._in_script:
            self._in_script = False
            self._add_script(''.join(self._script).strip())

    def _add_script(self, script):
        if not script.startswith(_PUSH_PREFIX):
            return
        payload = script[len(_PUSH_PREFIX):].rstrip(';').rstrip()
        if payload.endswith(')'):
            payload = payload[:-1]
        try:
            chunk = json.loads(payload)
        except ValueError:
            return
        if isinstance(chunk, list) and len(chunk) > 1 and isinstance(chunk[1], str):
            self._chunks.append(chunk[1])
            self._objects = None

    def has_page_data(self):
        """False when the page carries no Next.js data at all (layout changed or block page)."""
        return bool(self._chunks)

    def objects(self):
        if self._objects is None:
            found = []
            for line in ''.join(self._chunks).split('\n'):
                match = _ROW_RE.match(line)
                if not match:
                    continue
                payload = line[match.end():]
                if payload[:1] not in ('[', '{'):
                    continue
                try:
                    found.extend(_walk(json.loads(payload)))
                except ValueError:
                    continue
            self._objects = found
        return self._objects

    def link_position(self, href):
        """Where a link first appears in the rendered HTML (None if it does not)."""
        return self._link_order.get(site_path(href))

    def require_page_data(self, what):
        if not self.has_page_data():
            raise PageStructureError('no page data found for %s' % what)


class CollectionPageParser(NextPageParser):
    """
    Finds the video collections shown on a page (show, doc, sport, film/series pages).

    A collection block looks like
      {"title": "Выпуски", "collection": 879, "data": {"data": [{"type": "video", "href": ...}]}}
    and a collection page like
      {"collectionId": 209, "items": [{"type": "video", ...}]}.
    """

    def get_collections(self, page_path=None, item_types=('video',)):
        """
        [{'id', 'title', 'own', 'items'}] in page order without duplicates.
        'own' is True when the collection's items live under page_path
        (e.g. the episodes of a series, not the trailers of other shows).
        """
        collections = []
        seen = set()
        prefix = site_path(page_path) + '/' if page_path else None
        for obj in self.objects():
            cid = obj.get('collection', obj.get('collectionId'))
            if not isinstance(cid, int) or isinstance(cid, bool) or cid in seen:
                continue
            data = obj.get('data')
            items = data.get('data') if isinstance(data, dict) else obj.get('items')
            items = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
            if item_types and not any(i.get('type') in item_types for i in items):
                continue
            seen.add(cid)
            hrefs = [site_path(i.get('href') or '') for i in items]
            positions = sorted(p for p in (self.link_position(h) for h in hrefs if h != '/')
                               if p is not None)
            collections.append({
                'id': cid,
                'title': text(obj.get('title')),
                'own': bool(prefix) and any(h.startswith(prefix) for h in hrefs),
                'items': items,
                # median: a single item repeated in a banner higher up does not move the block
                'position': positions[len(positions) // 2] if positions else float('inf'),
            })
        # RSC rows arrive in any order: list the collections as the page shows them.
        collections.sort(key=lambda c: c['position'])
        return collections

    def get_directory(self, what, page_path=None):
        """Collections as folder entries: [{'href': 'collection:<id>', 'name': title}]."""
        self.require_page_data(what)
        entries = []
        for number, collection in enumerate(self.get_collections(page_path), 1):
            entries.append({'href': 'collection:%d' % collection['id'],
                            'name': collection['title'] or 'Видео %d' % number})
        return entries
