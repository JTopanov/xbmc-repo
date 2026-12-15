#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Sport: the video collections shown on https://www.1tv.ru/sport?all."""

from common import CollectionPageParser


class SportDirectoryParser(CollectionPageParser):
    """/sport shows collections such as "Записи трансляций" and "Документальные фильмы"."""

    def get_sport_directory(self):
        return self.get_directory('sport')


class SportItemsParser(CollectionPageParser):
    """A tournament page such as /sport/kubok-pervogo-kanala-po-hokkeyu."""
