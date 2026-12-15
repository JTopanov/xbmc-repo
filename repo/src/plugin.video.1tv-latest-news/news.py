#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""News: the latest news release of https://www.1tv.ru/news/issue."""

from common import (NextPageParser, PageStructureError, load_playlist,
                    news_playlist_url)


class NewsItemsParser(NextPageParser):
    """
    The page embeds the current release as
      {"release": ..., "fragments": [{"id": 561645, "videoMaterialPresent": true, ...}]}
    and the list of recent releases as {"initialItems": [...]}.
    video_materials.json?news_id=<any fragment id> returns the whole release.
    """

    def get_news_id(self):
        self.require_page_data('news')
        for key in ('fragments', 'initialItems'):
            for obj in self.objects():
                items = obj.get(key)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if isinstance(item, dict) and isinstance(item.get('id'), int) \
                            and item.get('videoMaterialPresent', True):
                        return item['id']
        raise PageStructureError('No news release found')

    def get_news_items(self):
        return load_playlist(news_playlist_url(self.get_news_id()))
