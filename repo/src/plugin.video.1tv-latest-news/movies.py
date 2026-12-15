#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Films: the video collections shown on https://www.1tv.ru/movies/vse-filmy."""

from common import CollectionPageParser


class MoviesDirectoryParser(CollectionPageParser):
    """/movies/vse-filmy shows collections such as "Фильмы в один клик: смотрите бесплатно"."""

    def get_movies_directory(self):
        return self.get_directory('movies')
