#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shows: the alphabetical list of https://www.1tv.ru/shows/all and the show pages."""

import re

from common import CollectionPageParser, NextPageParser, PageStructureError, text

SHOW_HREF = re.compile(r'^/shows/[^/?#]+$')


class ShowDirectoryParser(NextPageParser):
    """The list is embedded as {"id": 48, "title": "Поле чудес", "href": "/shows/pole-chudes"}."""

    def get_shows_directory(self):
        self.require_page_data('shows')
        shows = []
        seen = set()
        for obj in self.objects():
            href = obj.get('href')
            title = text(obj.get('title'))
            if not isinstance(href, str) or not title or href in seen:
                continue
            if SHOW_HREF.match(href) and 'abrakadabra' not in href:
                seen.add(href)
                shows.append({'href': href, 'name': title})
        if not shows:
            raise PageStructureError('No shows found')
        return shows


class ShowItemsParser(CollectionPageParser):
    """A show page: its video collections (Выпуски, Фрагменты, ...)."""
