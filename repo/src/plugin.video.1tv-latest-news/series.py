#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Series: the series of https://www.1tv.ru/movies/serialy-1 and the series pages."""

from urllib.parse import urlencode

from common import (API_URL, CollectionPageParser, PageStructureError,
                    load_json, site_path, text)

PER_PAGE = 100
MAX_PAGES = 10


def collection_api_url(collection_id, page):
    return '%s/www/v1/collection/%d?%s' % (API_URL, collection_id, urlencode(
        {'types': 'switching', 'page': page, 'per_page': PER_PAGE}))


def _entries(items):
    entries = []
    for item in items:
        href = item.get('href') if isinstance(item, dict) else None
        title = text(item.get('title')) if isinstance(item, dict) else ''
        if isinstance(href, str) and title and site_path(href).startswith('/movies/'):
            entries.append({'href': site_path(href), 'name': title})
    return entries


class SeriesDirectoryParser(CollectionPageParser):
    """
    The page embeds a collection of "switching" items (links to series pages).
    Only its first page is embedded, so the full list comes from the site's API:
    https://api.1tv.ru/www/v1/collection/<id>?types=switching&page=N&per_page=100
    """

    def get_series_collection(self):
        self.require_page_data('series')
        collections = self.get_collections(item_types=('switching',))
        if not collections:
            raise PageStructureError('No series collection found')
        return collections[0]

    def get_series_directory(self):
        collection = self.get_series_collection()
        series = []
        for page in range(1, MAX_PAGES + 1):
            answer = load_json(collection_api_url(collection['id'], page))
            data = answer.get('data') if isinstance(answer, dict) else None
            if not isinstance(data, list):
                break
            series.extend(_entries(data))
            meta = answer.get('meta') or {}
            if page >= int(meta.get('total_pages') or 1):
                break
        return series or _entries(collection['items'])


class SeriesItemsParser(CollectionPageParser):
    """A series page such as /movies/esenin: its episodes collection."""
