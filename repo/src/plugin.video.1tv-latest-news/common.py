# -*- coding: utf-8 -*-
"""Shared helpers: HTTP access with a browser-like User-Agent and JSON loading."""

import json
from urllib.request import Request, urlopen

BASE_URL = 'https://www.1tv.ru'
USER_AGENT = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')


class PageStructureError(Exception):
    """The expected element was not found: the site layout has probably changed."""


def absolute(link):
    """Make a site-relative or protocol-relative link absolute."""
    if link.startswith('//'):
        return 'https:' + link
    if link.startswith('http'):
        return link
    return BASE_URL + link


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


def require_link(link, what):
    """Raise a clear error when a parser did not find the playlist link."""
    if not link:
        raise PageStructureError('No playlist link found for %s' % what)
    return link
