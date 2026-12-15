#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Kodi plugin: play media from 1tv (Russia). Entry point: addon.py -> main().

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

from common import (LIVE_PLAYLIST_URL, CollectionPageParser, PageStructureError,
                    absolute, http_get, load_collection, load_json, site_path)
from doc import DocDirectoryParser
from movies import MoviesDirectoryParser
from news import NewsItemsParser
from series import SeriesDirectoryParser
from shows import ShowDirectoryParser
from sport import SportDirectoryParser

__author__ = "Dmitry Sandalov"
__copyright__ = "Copyright 2014-2021, Dmitry Sandalov"
__credits__ = []
__license__ = "GNU GPL v2.0"
__version__ = "2.3.2"
__maintainer__ = "Dmitry Sandalov"
__email__ = "dmitry@sandalov.org"
__status__ = "Development"


ADDON = xbmcaddon.Addon()
ADDON_NAME = ADDON.getAddonInfo('name')

base_url = 'plugin://plugin.video.1tv-latest-news/'
addon_handle = -1
args = {}

RESOLUTIONS = {'hd': 0, 'sd': 1, 'ld': 2}
QUALITY_NAMES = ('hd', 'sd', 'ld')
RUSSIA_ONLY_MARK = 'GEOBLOCK_RU'
RUSSIA_ONLY_LABEL = ' [только в России]'

LIVE_TITLE = 'Прямой эфир'
LIVE_PLOT = 'Первый канал в прямом эфире (как на https://www.1tv.ru/live)'

ROOT_ITEMS = [
    {'name': 'news', 'title': 'Новости'},
    {'name': 'shows', 'title': 'Шоу'},
    {'name': 'movies', 'title': 'Фильмы'},
    {'name': 'doc', 'title': 'Доккино'},
    {'name': 'series', 'title': 'Сериалы'},
    {'name': 'sport', 'title': 'Спорт'},
]

PAGES = {
    'news': 'https://www.1tv.ru/news/issue',
    'shows': 'https://www.1tv.ru/shows?all',
    'movies': 'https://www.1tv.ru/movies/vse-filmy',
    'doc': 'https://www.1tv.ru/doc',
    'series': 'https://www.1tv.ru/movies/serialy-1',
    'sport': 'https://www.1tv.ru/sport?all',
}

BASE_PREFIXES = ('https://www.1tv.ru/', 'http://www.1tv.ru/')

_live_mpd = None


def log(message, level=xbmc.LOGINFO):
    xbmc.log('[%s] %s' % (ADDON.getAddonInfo('id'), message), level)


def get_resolution():
    """Resolution index from the plugin settings (HD when unset or invalid)."""
    return RESOLUTIONS.get(ADDON.getSetting('video_res').strip().lower(), 0)


def get_html(link):
    """Download a page and return it as text."""
    return http_get(link).decode('utf-8', errors='replace')


def parse_page(link, parser):
    parser.feed(get_html(absolute(link)))
    parser.close()
    return parser


def is_russia_only(item):
    return any(RUSSIA_ONLY_MARK in (m.get('src') or '') for m in item.get('mbr') or [])


def add_directory_items(dir_items, is_folder, cache=True):
    external = 0
    for item in dir_items:
        title = item.get('title') or ''
        url_item = ''
        li_item = xbmcgui.ListItem(title)
        if is_folder:
            url_item = build_url({'mode': 'folder', 'foldername': item['name']})
        elif item.get('material_type') == 'video_material':
            url_item = get_url_for_item(item)
            if is_russia_only(item):
                li_item.setLabel(title + RUSSIA_ONLY_LABEL)
            li_item.setProperty('IsPlayable', 'true')
        elif item.get('material_type') == 'stream_material':
            url_item = get_url_for_stream_item(item)
            li_item.setProperty('IsPlayable', 'true')
            set_dash_properties(li_item)
        else:
            if item.get('material_type') == 'external_material':
                # played on another site (kino.1tv.ru, rutube.ru); 'sources' is only a trailer
                external += 1
            log("Skipping %s item: %s" % (item.get('material_type'), title), xbmc.LOGDEBUG)
            continue
        if not url_item:
            continue
        if item.get('poster'):
            li_item.setArt({'icon': item['poster'], 'thumb': item['poster']})
        xbmcplugin.addDirectoryItem(handle=addon_handle, url=url_item,
                                    listitem=li_item, isFolder=is_folder)
    xbmcplugin.endOfDirectory(addon_handle, cacheToDisc=cache)
    if external:
        show_info('%d videos play only on an external site (kino.1tv.ru) and are not listed'
                  % external)


def set_dash_properties(li_item):
    """
    Live DASH playback needs 'InputStream Adaptive':
    Add-ons -> VideoPlayer InputStream -> InputStream Adaptive
    """
    li_item.setMimeType('application/dash+xml')
    li_item.setContentLookup(False)
    li_item.setProperty('inputstream', 'inputstream.adaptive')
    li_item.setProperty('inputstream.adaptive.manifest_type', 'mpd')


def add_root_menu():
    """Live channel (resolved when played, so the stream link is fresh), then the sections."""
    li_item = xbmcgui.ListItem(LIVE_TITLE)
    li_item.setProperty('IsPlayable', 'true')
    if hasattr(li_item, 'getVideoInfoTag'):  # Kodi 20+
        li_item.getVideoInfoTag().setPlot(LIVE_PLOT)
    else:  # Kodi 19
        li_item.setInfo('video', {'title': LIVE_TITLE, 'plot': LIVE_PLOT})
    xbmcplugin.addDirectoryItem(handle=addon_handle, url=build_url({'mode': 'live'}),
                                listitem=li_item, isFolder=False)
    # not cached, so an updated add-on shows its new menu at once
    add_directory_items(ROOT_ITEMS, is_folder=True, cache=False)
    log('Main menu, version %s' % __version__)


def play_live():
    """Hand Kodi the live DASH manifest the site's /live player uses."""
    link = get_live_mpd_url()
    if not link:
        show_error(ADDON_NAME, 'The live stream is not available now')
        xbmcplugin.setResolvedUrl(addon_handle, False, xbmcgui.ListItem())
        return
    li_item = xbmcgui.ListItem(LIVE_TITLE, path=link)
    set_dash_properties(li_item)
    xbmcplugin.setResolvedUrl(addon_handle, True, li_item)


def add_folders(entries):
    """Folder entries [{'href', 'name'}] -> directory listing."""
    add_directory_items([{'title': e['name'], 'name': e['href']} for e in entries
                         if e.get('name') and 'stream' not in e['href']], is_folder=True)


def show_info(message):
    log(message)
    xbmcgui.Dialog().notification(ADDON_NAME, message, xbmcgui.NOTIFICATION_INFO, 5000)


def add_playlist_items(items, what):
    if not items:
        show_info('No videos in %s' % what)
    add_directory_items(items, is_folder=False)


def open_collection(collection_id):
    add_playlist_items(load_collection(collection_id), 'collection %s' % collection_id)


def open_page(link):
    """
    A show, doc, sport or series page: its own video collections.
    One collection is listed directly, several become folders.
    """
    path = site_path(link)
    parser = parse_page(link, CollectionPageParser())
    parser.require_page_data(path)
    collections = parser.get_collections(path)
    own = [c for c in collections if c['own']]
    if own:
        collections = own
    if not collections:
        show_info('No videos on %s' % path)
        xbmcplugin.endOfDirectory(addon_handle)
    elif len(collections) == 1:
        open_collection(collections[0]['id'])
    else:
        add_folders([{'href': 'collection:%d' % c['id'],
                      'name': c['title'] or 'Видео %d' % number}
                     for number, c in enumerate(collections, 1)])


def get_url_for_item(item):
    mbr = item.get('mbr') or []
    if not mbr:
        # No per-quality files: fall back to the adaptive HLS playlist, if any.
        for source in item.get('sources') or []:
            if 'mpegurl' in (source.get('type') or '').lower() and source.get('src'):
                return absolute(source['src'])
        log("Item has no video links: %s" % item.get('title'), xbmc.LOGWARNING)
        return ''
    src = mbr[check_resolution(item)].get('src') or ''
    if not src:
        return ''
    # //host/path/<name>_3800.mp4 -> https://host/path/<name>_,3800,.mp4.urlset/master.m3u8
    url_parts = src.rsplit('_', 1)
    if len(url_parts) == 2:
        bitrate, dot, extension = url_parts[1].partition('.')
        if bitrate.isdigit() and dot and extension:
            return absolute(url_parts[0] + '_,' + bitrate + ',.' + extension
                            + '.urlset/master.m3u8')
    log("Cannot build HLS link, using the file: %s" % src, xbmc.LOGWARNING)
    return absolute(src)


def get_live_mpd_url():
    """The live DASH manifest offered by the site's stream API (cached per run)."""
    global _live_mpd
    if _live_mpd is None:
        _live_mpd = ''
        try:
            answer = load_json(LIVE_PLAYLIST_URL)
            for link in answer.get('mpd') or []:
                if isinstance(link, str) and link.startswith('http'):
                    _live_mpd = link
                    break
            if not _live_mpd:
                log('The stream API offers no DASH stream (country %s)'
                    % answer.get('country'), xbmc.LOGWARNING)
        except (OSError, ValueError, AttributeError) as err:
            log('Cannot load the live stream playlist: %s' % err, xbmc.LOGWARNING)
    return _live_mpd


def get_url_for_stream_item(item):
    """
    Programmes still on air or not yet archived are played from the live
    channel with its DVR window. (The old 'e=<stream_begin_at>' parameter
    did not seek: the server ignores it.)
    """
    link = get_live_mpd_url()
    if not link:
        log("No live stream for: %s" % item.get('title'), xbmc.LOGWARNING)
    return link


def build_url(query):
    """Plugin navigation."""
    return base_url + '?' + urlencode(query)


def check_resolution(video):
    """
    Index into video['mbr'] of the format to play: the configured quality,
    else the next lower one, else the closest higher one.
    (Some videos have only one resolution, some only 'sd' and 'ld'.)
    :param video: playlist item with a non-empty 'mbr' list
    :return: index into video['mbr']
    """
    resolution = get_resolution()
    mbr = video['mbr']
    ranks = [QUALITY_NAMES.index(m.get('name')) if m.get('name') in QUALITY_NAMES else None
             for m in mbr]
    if all(rank is None for rank in ranks):
        # unnamed formats: assume HD, SD, LD order
        return resolution if len(mbr) >= resolution + 1 else len(mbr) - 1
    lower = [(rank, i) for i, rank in enumerate(ranks) if rank is not None and rank >= resolution]
    if lower:
        return min(lower)[1]
    return max((rank, i) for i, rank in enumerate(ranks) if rank is not None)[1]


def show_error(heading, message):
    log('%s: %s' % (heading, message), xbmc.LOGERROR)
    xbmcgui.Dialog().notification(heading, message, xbmcgui.NOTIFICATION_ERROR, 7000)


def open_folder(foldername):
    if foldername == 'news':
        parser = parse_page(PAGES['news'], NewsItemsParser())
        add_playlist_items(parser.get_news_items(), 'the news release')
    elif foldername == 'shows':
        add_folders(parse_page(PAGES['shows'], ShowDirectoryParser()).get_shows_directory())
    elif foldername == 'movies':
        add_folders(parse_page(PAGES['movies'], MoviesDirectoryParser()).get_movies_directory())
    elif foldername == 'doc':
        add_folders(parse_page(PAGES['doc'], DocDirectoryParser()).get_doc_directory())
    elif foldername == 'series':
        add_folders(parse_page(PAGES['series'], SeriesDirectoryParser()).get_series_directory())
    elif foldername == 'sport':
        add_folders(parse_page(PAGES['sport'], SportDirectoryParser()).get_sport_directory())
    elif foldername.startswith('collection:'):
        open_collection(int(foldername.split(':', 1)[1]))
    elif foldername.startswith('/') or foldername.startswith(BASE_PREFIXES):
        # show, doc, sport and series pages (also folders saved by older versions)
        open_page(foldername)
    else:
        li = xbmcgui.ListItem(foldername + ' (not supported)')
        xbmcplugin.addDirectoryItem(handle=addon_handle,
                                    url='http://localhost/not_supported_yet.mkv',
                                    listitem=li)
        xbmcplugin.endOfDirectory(addon_handle)



def run():
    mode = args.get('mode', None)
    if mode is None:
        add_root_menu()
    elif mode[0] == 'live':
        play_live()
    elif mode[0] == 'folder':
        open_folder(args['foldername'][0])


def fail():
    """Tell Kodi the request failed: a play request or a directory listing."""
    if args.get('mode', [None])[0] == 'live':
        xbmcplugin.setResolvedUrl(addon_handle, False, xbmcgui.ListItem())
    else:
        xbmcplugin.endOfDirectory(addon_handle, succeeded=False)


def main(argv=None):
    global base_url, addon_handle, args
    argv = sys.argv if argv is None else argv
    base_url = argv[0]
    addon_handle = int(argv[1])
    args = parse_qs(argv[2][1:]) if len(argv) > 2 else {}

    xbmcplugin.setContent(addon_handle, 'videos')
    try:
        run()
    except HTTPError as err:
        hint = ' (the site may block your region)' if err.code in (403, 451) else ''
        show_error(ADDON_NAME, 'HTTP %s while loading %s%s' % (err.code, err.url, hint))
        fail()
    except PageStructureError as err:
        show_error(ADDON_NAME, 'The 1tv.ru page layout has changed: %s' % err)
        fail()
    except OSError as err:  # URLError, timeouts, no network
        show_error(ADDON_NAME, 'No connection: %s' % err)
        fail()
    except Exception:  # keep the traceback in kodi.log instead of a silent failure
        log(traceback.format_exc(), xbmc.LOGERROR)
        show_error(ADDON_NAME, 'Unexpected error, see kodi.log')
        fail()

