#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Kodi plugin: play media from 1tv (Russia).

Compatible with Kodi 19 (Matrix), 20 (Nexus) and 21 (Omega).
"""

import sys
import traceback
from urllib.error import HTTPError
from urllib.parse import parse_qs
from urllib.parse import urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from common import PageStructureError, absolute, http_get
from doc import DocDirectoryParser, DocItemsParser
from movies import MoviesItemsParser
from news import NewsItemsParser
from series import SeriesDirectoryParser, SeriesItemsParser
from shows import ShowDirectoryParser, ShowItemsParser
from sport import SportDirectoryParser, SportItemsParser

__author__ = "Dmitry Sandalov"
__copyright__ = "Copyright 2014-2021, Dmitry Sandalov"
__credits__ = []
__license__ = "GNU GPL v2.0"
__version__ = "2.2.0"
__maintainer__ = "Dmitry Sandalov"
__email__ = "dmitry@sandalov.org"
__status__ = "Development"

ADDON = xbmcaddon.Addon()
ADDON_NAME = ADDON.getAddonInfo('name')

base_url = sys.argv[0]
addon_handle = int(sys.argv[1])
args = parse_qs(sys.argv[2][1:])

RESOLUTIONS = {'hd': 0, 'sd': 1, 'ld': 2}


def log(message, level=xbmc.LOGINFO):
    xbmc.log('[%s] %s' % (ADDON.getAddonInfo('id'), message), level)


def get_resolution():
    """Resolution index from the plugin settings (HD when unset or invalid)."""
    return RESOLUTIONS.get(ADDON.getSetting('video_res').strip().lower(), 0)


def add_directory_items(dir_items, is_folder):
    for item in dir_items:
        li_item = xbmcgui.ListItem(item['title'])
        if is_folder:
            url_item = build_url({'mode': 'folder', 'foldername': item['name']})
        elif item.get('material_type') == 'video_material':
            url_item = get_url_for_item(item)
            li_item.setProperty('IsPlayable', 'true')
        elif item.get('material_type') == 'stream_material':
            # Needs 'InputStream Adaptive':
            # Add-ons -> VideoPlayer InputStream -> InputStream Adaptive
            url_item = get_url_for_stream_item(item)
            li_item.setProperty('IsPlayable', 'true')
            li_item.setMimeType('application/dash+xml')
            li_item.setContentLookup(False)
            li_item.setProperty('inputstream', 'inputstream.adaptive')
            li_item.setProperty('inputstream.adaptive.manifest_type', 'mpd')
        else:
            log("Not a folder and unable to get url_item", xbmc.LOGWARNING)
            continue
        if not url_item:
            continue
        if item.get('poster'):
            li_item.setArt({'icon': item['poster'], 'thumb': item['poster']})
        xbmcplugin.addDirectoryItem(handle=addon_handle, url=url_item,
                                    listitem=li_item, isFolder=is_folder)
    xbmcplugin.endOfDirectory(addon_handle)


def get_html(link):
    """Download a page and return it as text."""
    return http_get(link).decode('utf-8', errors='replace')


def get_sport_directory():
    parser = SportDirectoryParser()
    parser.feed(get_html('https://www.1tv.ru/sport?all'))
    return parser.get_sport_directory()


def get_shows_directory():
    parser = ShowDirectoryParser()
    parser.feed(get_html('https://www.1tv.ru/shows?all'))
    return parser.get_shows_directory()


def get_doc_directory():
    parser = DocDirectoryParser()
    parser.feed(get_html('https://www.1tv.ru/doc'))
    return parser.get_doc_directory()


def get_series_directory():
    parser = SeriesDirectoryParser()
    parser.feed(get_html('https://www.1tv.ru/movies/vse-filmy'))
    return parser.get_series_directory()


def add_items_from_page(link, parser, getter):
    parser.feed(get_html(absolute(link)))
    add_directory_items(getattr(parser, getter)(), is_folder=False)


def add_sport_items(folder):
    add_items_from_page(folder, SportItemsParser(), 'get_sport_items')


def add_show_items(folder):
    add_items_from_page(folder, ShowItemsParser(), 'get_show_items')


def add_doc_items(folder):
    add_items_from_page(folder, DocItemsParser(), 'get_doc_items')


def add_series_items(folder):
    add_items_from_page(folder, SeriesItemsParser(), 'get_series_items')


def add_news_items():
    add_items_from_page('/news/issue', NewsItemsParser(), 'get_news_items')


def add_movies_items():
    add_items_from_page('/movies/vse-filmy', MoviesItemsParser(), 'get_movies_items')


def get_url_for_item(item):
    mbr = item.get('mbr') or []
    if not mbr:
        log("Item has no video links: %s" % item.get('title'), xbmc.LOGWARNING)
        return ''
    res = check_resolution(item)
    url_item = ''
    try:
        url_parts = mbr[res]['src'].rsplit('_', 1)
        url_parts1 = url_parts[1].split('.')
        bitrate = url_parts1[0]
        extension = url_parts1[1]
        url_item = "https:" + url_parts[0] + "_," + bitrate + ",." \
                   + extension + ".urlset/master.m3u8"
    except (IndexError, KeyError):
        log("Cannot find link for current resolution", xbmc.LOGWARNING)
    if not url_item:
        url_item = absolute(mbr[res]['src'])
    return url_item


def get_url_for_stream_item(item):
    link = "https://edge2.1internet.tv/dash-live11/streams/1tv/1tvdash.mpd"
    if item and "stream_begin_at" in item:
        link += "?e=%s" % item["stream_begin_at"]
    return link


def build_url(query):
    """Plugin navigation."""
    return base_url + '?' + urlencode(query)


def check_resolution(video):
    """
    Select the best resolution with respect to settings.
    (Some video files have only one resolution.)
    :param video: list of formats for selected video
    :return: resolution
    """
    resolution = get_resolution()
    max_res = len(video['mbr'])
    return resolution if max_res >= resolution + 1 else max_res - 1


def show_error(heading, message):
    log('%s: %s' % (heading, message), xbmc.LOGERROR)
    xbmcgui.Dialog().notification(heading, message, xbmcgui.NOTIFICATION_ERROR, 7000)


def open_folder(foldername):
    if foldername == 'shows':
        shows = []
        for show in get_shows_directory():
            if 'stream' not in show['href'] and 'name' in show:
                shows.append({'title': show['name'], 'name': show['href']})
        add_directory_items(shows, is_folder=True)
    elif '/shows/' in foldername:
        add_show_items(foldername)
    elif foldername == 'sport':
        sports = []
        for sport in get_sport_directory():
            if 'stream' not in sport['href'] and 'name' in sport:
                sports.append({'title': sport['name'], 'name': sport['href']})
        add_directory_items(sports, is_folder=True)
    elif '/sport/' in foldername:
        add_sport_items(foldername)
    elif foldername == 'doc':
        docs = []
        for doc in get_doc_directory():
            if 'name' in doc:
                docs.append({'title': doc['name'], 'name': doc['href']})
        add_directory_items(docs, is_folder=True)
    elif '/doc/' in foldername:
        add_doc_items(foldername)
    elif foldername == 'news':
        add_news_items()
    elif foldername == 'movies':
        add_movies_items()
    elif foldername == 'series':
        series = []
        for series_item in get_series_directory():
            if 'stream' not in series_item['href'] and 'name' in series_item:
                series.append({'title': series_item['name'], 'name': series_item['href']})
        add_directory_items(series, is_folder=True)
    elif '/movies/' in foldername:
        add_series_items(foldername)
    else:
        li = xbmcgui.ListItem(foldername + ' (not supported)')
        xbmcplugin.addDirectoryItem(handle=addon_handle,
                                    url='http://localhost/not_supported_yet.mkv',
                                    listitem=li)
        xbmcplugin.endOfDirectory(addon_handle)


def run():
    mode = args.get('mode', None)
    if mode is None:
        root_items = [
            {'name': 'news', 'title': 'Новости'},
            {'name': 'shows', 'title': 'Шоу'},
            {'name': 'movies', 'title': 'Фильмы'},
            {'name': 'doc', 'title': 'Доккино'},
            {'name': 'series', 'title': 'Сериалы'},
            {'name': 'sport', 'title': 'Спорт'}
        ]
        add_directory_items(root_items, is_folder=True)
    elif mode[0] == 'folder':
        open_folder(args['foldername'][0])


xbmcplugin.setContent(addon_handle, 'videos')

try:
    run()
except HTTPError as err:
    hint = ' (the site may block your region)' if err.code in (403, 451) else ''
    show_error(ADDON_NAME, 'HTTP %s while loading %s%s' % (err.code, err.url, hint))
    xbmcplugin.endOfDirectory(addon_handle, succeeded=False)
except PageStructureError as err:
    show_error(ADDON_NAME, 'The 1tv.ru page layout has changed: %s' % err)
    xbmcplugin.endOfDirectory(addon_handle, succeeded=False)
except OSError as err:  # URLError, timeouts, no network
    show_error(ADDON_NAME, 'No connection: %s' % err)
    xbmcplugin.endOfDirectory(addon_handle, succeeded=False)
except Exception:  # keep the traceback in kodi.log instead of a silent failure
    log(traceback.format_exc(), xbmc.LOGERROR)
    show_error(ADDON_NAME, 'Unexpected error, see kodi.log')
    xbmcplugin.endOfDirectory(addon_handle, succeeded=False)
