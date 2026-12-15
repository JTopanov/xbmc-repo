#!/usr/bin/env python
# -*- coding: utf-8 -*-

from html.parser import HTMLParser
from common import absolute, load_json, require_link


class MoviesItemsParser(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self)
        self.json_link = None


    def handle_starttag(self, tag, attrs):
        if tag == 'div':
            for name, value in attrs:
                if name == 'data-playlist-url':
                    self.json_link = absolute(value)

    def get_movies_items(self):
        return load_json(require_link(self.json_link, 'movies'))
