#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Documentaries: the collections shown on https://www.1tv.ru/doc."""

from common import CollectionPageParser


class DocDirectoryParser(CollectionPageParser):
    """/doc shows one collection per topic (Все фильмы, История, Наука, ...)."""

    def get_doc_directory(self):
        return self.get_directory('doc')


class DocItemsParser(CollectionPageParser):
    """A topic page such as /doc/pro-nauku ({"collectionId": 209, ...})."""
