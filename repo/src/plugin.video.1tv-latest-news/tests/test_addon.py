# -*- coding: utf-8 -*-
"""
Offline tests for plugin.video.1tv-latest-news.

Run from the add-on folder:  python -m unittest discover -s tests -v
(standard library only, so it also runs with LibreELEC's /usr/bin/python3).

HTML fixtures were fetched from www.1tv.ru on 2026-12-15 from both the
development laptop (fixtures/laptop) and the Raspberry Pi (fixtures/pi);
JSON fixtures are trimmed copies of the playlists those pages lead to.
"""

import io
import json
import os
import sys
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON_DIR = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, 'fixtures')
sys.path[:0] = [os.path.join(HERE, 'kodi_fakes'), ADDON_DIR]

import xbmc  # noqa: E402  (fakes)
import xbmcaddon  # noqa: E402
import xbmcgui  # noqa: E402
import xbmcplugin  # noqa: E402

import plugin as addon  # noqa: E402  (addon.py only calls plugin.main())
import common  # noqa: E402
from common import CollectionPageParser, NextPageParser, PageStructureError  # noqa: E402
from doc import DocDirectoryParser, DocItemsParser  # noqa: E402
from movies import MoviesDirectoryParser  # noqa: E402
from news import NewsItemsParser  # noqa: E402
from series import SeriesDirectoryParser  # noqa: E402
from shows import ShowDirectoryParser, ShowItemsParser  # noqa: E402
from sport import SportDirectoryParser  # noqa: E402

SOURCES = ('laptop', 'pi')
MAIN_PAGES = {
    'news': 'news_issue', 'shows': 'shows_all', 'doc': 'doc',
    'sport': 'sport_all', 'movies': 'movies_vse-filmy',
}


def html(name, source='laptop'):
    with io.open(os.path.join(FIXTURES, source, name + '.html'), encoding='utf-8') as f:
        return f.read()


def json_fixture(name):
    with io.open(os.path.join(FIXTURES, 'json', name), encoding='utf-8') as f:
        return json.load(f)


def parse(parser, name, source='laptop'):
    parser.feed(html(name, source))
    parser.close()
    return parser


# ---------------------------------------------------------------- fake network

PAGE_FIXTURES = {
    '/news/issue': 'news_issue', '/shows': 'shows_all', '/doc': 'doc',
    '/sport': 'sport_all', '/movies/vse-filmy': 'movies_vse-filmy',
    '/movies/serialy-1': 'movies_serialy-1', '/shows/pole-chudes': 'show_pole-chudes',
    '/shows/vremya-pokazhet': 'show_vremya-pokazhet', '/movies/esenin': 'movies_esenin',
    '/doc/pro-nauku': 'doc_pro-nauku', '/sport/kubok-pervogo-kanala-po-hokkeyu': 'sport_kubok-hokkey',
}
COLLECTION_FIXTURES = {
    '26': 'collection_26.json', '607': 'collection_607.json', '209': 'collection_607.json',
    '3238': 'collection_3238.json', '5840': 'collection_5840.json',
    '6843': 'collection_6843.json', '4422': 'collection_4422_empty.json',
}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FakeWeb(object):
    """Replaces common.urlopen: serves fixtures, records requests, can fail on purpose."""

    def __init__(self, source='laptop'):
        self.source = source
        self.requests = []
        self.overrides = {}  # url substring -> bytes or exception

    def __call__(self, request, timeout=None):
        url = request.full_url
        self.requests.append(url)
        assert request.get_header('User-agent', '').startswith('Mozilla/5.0'), 'browser UA expected'
        for part, answer in self.overrides.items():
            if part in url:
                if isinstance(answer, Exception):
                    raise answer
                return FakeResponse(answer)
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if parsed.netloc == 'www.1tv.ru' and parsed.path == '/video_materials.json':
            if 'news_id' in query:
                return self._file('json', 'news_id_561646.json')
            name = COLLECTION_FIXTURES.get(query.get('collection_id', [''])[0])
            if name:
                return self._file('json', name)
        elif parsed.netloc == 'www.1tv.ru' and parsed.path in PAGE_FIXTURES:
            return self._file(self.source, PAGE_FIXTURES[parsed.path] + '.html')
        elif parsed.netloc == 'api.1tv.ru' and parsed.path == '/www/v1/collection/5839':
            return self._file('json', 'api_collection_5839.json')
        elif url == common.LIVE_PLAYLIST_URL:
            return self._file('json', 'stream_1tvch-v1_as_array.json')
        raise HTTPError(url, 404, 'Not Found (no fixture)', {}, None)

    def _file(self, folder, name):
        path = os.path.join(FIXTURES, folder, name)
        if folder in SOURCES and not os.path.exists(path):
            path = os.path.join(FIXTURES, 'laptop', name)
        with open(path, 'rb') as f:
            return FakeResponse(f.read())


class WebTestCase(unittest.TestCase):
    source = 'laptop'

    def setUp(self):
        self.web = FakeWeb(self.source)
        self._urlopen = common.urlopen
        common.urlopen = self.web
        addon._live_mpd = None
        xbmcaddon.settings['video_res'] = 'HD'
        for module in (xbmc, xbmcgui, xbmcplugin):
            module.reset()

    def tearDown(self):
        common.urlopen = self._urlopen


# ---------------------------------------------------------------- parsers

class NextPageParserTest(unittest.TestCase):
    def test_page_without_next_data(self):
        parser = NextPageParser()
        parser.feed('<html><body><div data-playlist-url="/x"></div></body></html>')
        self.assertFalse(parser.has_page_data())
        self.assertEqual(parser.objects(), [])
        self.assertRaises(PageStructureError, parser.require_page_data, 'test')

    def test_broken_push_payload_is_ignored(self):
        parser = NextPageParser()
        parser.feed('<script>self.__next_f.push([1,"0:{\\"a\\":1}\\n"])</script>'
                    '<script>self.__next_f.push([1,"broken</script>'
                    '<script>self.__next_f.push([1,"1:{\\"b\\":[{\\"c\\":2}]}\\n"])</script>')
        self.assertTrue(parser.has_page_data())
        self.assertEqual(parser.objects(), [{'a': 1}, {'b': [{'c': 2}]}, {'c': 2}])

    def test_all_main_pages_carry_next_data(self):
        for source in SOURCES:
            for name in MAIN_PAGES.values():
                with self.subTest(source=source, page=name):
                    self.assertTrue(parse(NextPageParser(), name, source).has_page_data())


class OldAssumptionsTest(unittest.TestCase):
    """Documents why 2.2.0 broke: none of its markers exist on the 2026 site."""

    def test_old_markers_are_gone(self):
        markers = ['data-playlist-url', 'class="archive"', 'id="page-title"',
                   'secondary_submenu_wrapper', 'collection_id=']
        for source in SOURCES:
            for name in MAIN_PAGES.values():
                page = html(name, source)
                for marker in markers:
                    self.assertNotIn(marker, page, '%s/%s' % (source, name))


class NewsParserTest(WebTestCase):
    def test_news_id_from_current_release(self):
        for source in SOURCES:
            self.assertEqual(parse(NewsItemsParser(), 'news_issue', source).get_news_id(), 561645)

    def test_news_items(self):
        items = parse(NewsItemsParser(), 'news_issue').get_news_items()
        self.assertEqual(len(items), 9)
        self.assertIn('news_id=561645', self.web.requests[-1])
        for item in items:
            self.assertEqual(item['material_type'], 'video_material')
            self.assertTrue(item['title'])
            self.assertTrue(item['poster'].startswith('https://'))
            self.assertEqual([m['name'] for m in item['mbr']], ['hd', 'sd', 'ld'])

    def test_page_without_release(self):
        parser = parse(NewsItemsParser(), 'doc')  # Next.js page, but no news on it
        self.assertRaises(PageStructureError, parser.get_news_id)

    def test_page_without_next_data(self):
        parser = NewsItemsParser()
        parser.feed('<html><body>Доступ запрещен</body></html>')
        self.assertRaises(PageStructureError, parser.get_news_items)


class ShowsParserTest(unittest.TestCase):
    def test_directory(self):
        for source in SOURCES:
            shows = parse(ShowDirectoryParser(), 'shows_all', source).get_shows_directory()
            self.assertGreater(len(shows), 150, source)
            self.assertIn({'href': '/shows/pole-chudes', 'name': 'Поле чудес'}, shows)
            hrefs = [s['href'] for s in shows]
            self.assertEqual(len(hrefs), len(set(hrefs)))
            for show in shows:
                self.assertRegex(show['href'], r'^/shows/[^/?]+$')
                self.assertTrue(show['name'])

    def test_directory_without_shows(self):
        parser = parse(ShowDirectoryParser(), 'news_issue')
        self.assertRaises(PageStructureError, parser.get_shows_directory)

    def test_show_page_collections(self):
        collections = parse(ShowItemsParser(), 'show_pole-chudes').get_collections('/shows/pole-chudes')
        self.assertEqual([(c['id'], c['title'], c['own']) for c in collections],
                         [(879, 'Выпуски', True), (6034, 'Фрагменты', True)])


class DocParserTest(unittest.TestCase):
    def test_directory(self):
        for source in SOURCES:
            docs = parse(DocDirectoryParser(), 'doc', source).get_doc_directory()
            self.assertEqual(len(docs), 11)
            self.assertEqual(docs[0], {'href': 'collection:607', 'name': 'Все фильмы'})
            self.assertIn({'href': 'collection:209', 'name': 'Наука'}, docs)

    def test_topic_page(self):
        collections = parse(DocItemsParser(), 'doc_pro-nauku').get_collections('/doc/pro-nauku')
        self.assertEqual([c['id'] for c in collections], [209])

    def test_no_page_data(self):
        parser = DocDirectoryParser()
        parser.feed('<html></html>')
        self.assertRaises(PageStructureError, parser.get_doc_directory)


class SportParserTest(unittest.TestCase):
    def test_directory(self):
        for source in SOURCES:
            sport = parse(SportDirectoryParser(), 'sport_all', source).get_sport_directory()
            self.assertEqual(sport[0], {'href': 'collection:6843', 'name': 'Записи трансляций'})
            ids = [s['href'] for s in sport]
            self.assertNotIn('collection:7705', ids)  # links to tournaments, not videos
            self.assertEqual(len(ids), 6)

    def test_tournament_page(self):
        collections = parse(SportDirectoryParser(), 'sport_kubok-hokkey').get_collections(
            '/sport/kubok-pervogo-kanala-po-hokkeyu')
        self.assertEqual([c['id'] for c in collections if c['own']], [5428, 6453])


class MoviesParserTest(unittest.TestCase):
    def test_directory(self):
        for source in SOURCES:
            movies = parse(MoviesDirectoryParser(), 'movies_vse-filmy', source).get_movies_directory()
            # the order of the blocks differs between requests; the set does not
            self.assertEqual({m['href'] for m in movies},
                             {'collection:533', 'collection:5840', 'collection:6540'})
            self.assertIn({'href': 'collection:5840',
                           'name': 'Фильмы в один клик: смотрите бесплатно'}, movies)


class SeriesParserTest(WebTestCase):
    def test_series_collection(self):
        collection = parse(SeriesDirectoryParser(), 'movies_serialy-1').get_series_collection()
        self.assertEqual(collection['id'], 5839)

    def test_directory_from_api(self):
        series = parse(SeriesDirectoryParser(), 'movies_serialy-1').get_series_directory()
        self.assertEqual(len(series), 20)
        self.assertEqual(series[0], {'href': '/movies/mosgaz-delo-11-rozygrysh-retro-detektiv',
                                     'name': 'Мосгаз. Дело №11: Розыгрыш'})
        self.assertIn('api.1tv.ru/www/v1/collection/5839?types=switching&page=1',
                      self.web.requests[-1])

    def test_directory_falls_back_to_embedded_items(self):
        self.web.overrides['api.1tv.ru'] = b'{"meta": {}, "data": null}'
        series = parse(SeriesDirectoryParser(), 'movies_serialy-1').get_series_directory()
        self.assertEqual(len(series), 12)

    def test_series_page_prefers_its_own_episodes(self):
        collections = parse(CollectionPageParser(), 'movies_esenin').get_collections('/movies/esenin')
        self.assertEqual([(c['id'], c['own']) for c in collections], [(7098, False), (3238, True)])


# ---------------------------------------------------------------- addon.py helpers

NEWS_SRC = ('//balancer-vod.1tv.ru/video/multibitrate/video/2026/12/15/'
            'e64b41eb-a667-40b7-86eb-7a9740e9f7bc_HD-news-2026_12_15-12_10_54_%s.mp4')


class ResolutionTest(WebTestCase):
    def check(self, setting, names, expected):
        xbmcaddon.settings['video_res'] = setting
        self.assertEqual(addon.check_resolution({'mbr': [{'name': n, 'src': n} for n in names]}),
                         expected, '%s %s' % (setting, names))

    def test_full_set(self):
        self.check('HD', ['hd', 'sd', 'ld'], 0)
        self.check('SD', ['hd', 'sd', 'ld'], 1)
        self.check('LD', ['hd', 'sd', 'ld'], 2)

    def test_missing_hd(self):  # 11 of 42 films in collection 5840 look like this
        self.check('HD', ['sd', 'ld'], 0)
        self.check('SD', ['sd', 'ld'], 0)  # 2.2.0 picked index 1 = LD here
        self.check('LD', ['sd', 'ld'], 1)

    def test_only_higher_quality_available(self):
        self.check('LD', ['hd', 'sd'], 1)
        self.check('LD', ['hd'], 0)

    def test_unnamed_formats_keep_old_behaviour(self):
        self.check('LD', [None, None, None], 2)
        self.check('LD', [None], 0)
        self.check('SD', [None, None], 1)

    def test_bad_setting_means_hd(self):
        self.check('', ['hd', 'sd', 'ld'], 0)
        self.check('4K', ['hd', 'sd', 'ld'], 0)


class UrlForItemTest(WebTestCase):
    def item(self, names=('hd', 'sd', 'ld')):
        rates = {'hd': '3800', 'sd': '950', 'ld': '350'}
        return {'title': 't', 'material_type': 'video_material',
                'mbr': [{'name': n, 'src': NEWS_SRC % rates[n]} for n in names]}

    def test_hls_url_matches_real_src(self):
        url = addon.get_url_for_item(self.item())
        self.assertEqual(url, 'https:' + (NEWS_SRC % ',3800,').replace('.mp4', '.mp4.urlset/master.m3u8'))
        self.assertTrue(url.endswith('_HD-news-2026_12_15-12_10_54_,3800,.mp4.urlset/master.m3u8'))

    def test_hls_url_for_each_quality(self):
        for setting, rate in (('SD', '950'), ('LD', '350')):
            xbmcaddon.settings['video_res'] = setting
            self.assertIn('_,%s,.mp4.urlset/master.m3u8' % rate, addon.get_url_for_item(self.item()))

    def test_all_fixture_items_give_hls_urls(self):
        for name in ('news_id_561646.json', 'collection_607.json', 'collection_5840.json',
                     'collection_6843.json', 'collection_3238.json'):
            for item in json_fixture(name):
                url = addon.get_url_for_item(item)
                self.assertRegex(url, r'^https://balancer-vod\.1tv\.ru/.+_,\d+,\.mp4\.urlset/master\.m3u8$')

    def test_src_without_bitrate_is_used_as_is(self):
        item = {'mbr': [{'name': 'hd', 'src': '//example.org/video/file.mp4'}]}
        self.assertEqual(addon.get_url_for_item(item), 'https://example.org/video/file.mp4')

    def test_no_mbr_uses_hls_source(self):
        item = {'mbr': [], 'sources': [{'type': 'video/mp4', 'src': 'https://x/a.mp4'},
                                       {'type': 'application/x-mpegURL', 'src': 'https://x/a.m3u8'}]}
        self.assertEqual(addon.get_url_for_item(item), 'https://x/a.m3u8')

    def test_no_links_at_all(self):
        self.assertEqual(addon.get_url_for_item({'title': 'x', 'mbr': []}), '')
        self.assertEqual(addon.get_url_for_item({'title': 'x'}), '')

    def test_live_stream_url_from_stream_api(self):
        expected = json_fixture('stream_1tvch-v1_as_array.json')['mpd'][0]
        self.assertEqual(addon.get_url_for_stream_item({'stream_begin_at': 1797321729}), expected)
        self.assertNotIn('edge2.1internet.tv/dash-live11', expected)

    def test_live_stream_api_failure(self):
        self.web.overrides[common.LIVE_PLAYLIST_URL] = HTTPError('u', 503, 'down', {}, None)
        self.assertEqual(addon.get_url_for_stream_item({}), '')

    def test_live_stream_api_without_dash(self):
        self.web.overrides[common.LIVE_PLAYLIST_URL] = b'{"country": "XX", "hls": ["no_src"], "mpd": []}'
        self.assertEqual(addon.get_url_for_stream_item({}), '')


# ---------------------------------------------------------------- whole plugin runs

class PluginRunTest(WebTestCase):
    def run_plugin(self, query=''):
        addon.main(['plugin://plugin.video.1tv-latest-news/', '7', query])
        return xbmcplugin.items

    def folder(self, name):
        return self.run_plugin('?mode=folder&foldername=' + name)

    def assert_ok(self):
        self.assertEqual(xbmcplugin.ended, [True])
        errors = [n for n in xbmcgui.notifications if n[2] == xbmcgui.NOTIFICATION_ERROR]
        self.assertEqual(errors, [])
        self.assertFalse([m for level, m in xbmc.logged if 'Traceback' in m])

    def assert_error(self, *fragments):
        self.assertEqual(xbmcplugin.ended, [False])
        self.assertEqual(len(xbmcgui.notifications), 1)
        heading, message, icon = xbmcgui.notifications[0]
        self.assertEqual(icon, xbmcgui.NOTIFICATION_ERROR)
        for fragment in fragments:
            self.assertIn(fragment, message)

    def test_root(self):
        items = self.run_plugin('')
        self.assert_ok()
        self.assertEqual([i['listitem'].label for i in items],
                         ['Прямой эфир', 'Новости', 'Шоу', 'Фильмы', 'Доккино', 'Сериалы', 'Спорт'])
        live = items[0]
        self.assertFalse(live['isFolder'])
        self.assertEqual(live['listitem'].properties['IsPlayable'], 'true')
        self.assertEqual(parse_qs(urlparse(live['url']).query), {'mode': ['live']})
        self.assertTrue(all(i['isFolder'] for i in items[1:]))
        self.assertEqual(xbmcplugin.cached, [False])  # Kodi must not keep an old menu
        self.assertIn((xbmc.LOGINFO, '[plugin.video.1tv-latest-news] Main menu, version %s'
                       % addon.__version__), xbmc.logged)
        # the live link is fetched only when played, so the menu needs no network
        self.assertEqual(self.web.requests, [])

    def test_live_resolves_to_stream_api_dash(self):
        items = self.run_plugin('?mode=live')
        self.assertEqual(items, [])
        self.assertEqual(xbmcplugin.ended, [])
        self.assertEqual(len(xbmcplugin.resolved), 1)
        succeeded, listitem = xbmcplugin.resolved[0]
        self.assertTrue(succeeded)
        self.assertEqual(listitem.path, json_fixture('stream_1tvch-v1_as_array.json')['mpd'][0])
        self.assertEqual(listitem.properties['inputstream'], 'inputstream.adaptive')
        self.assertEqual(listitem.properties['inputstream.adaptive.manifest_type'], 'mpd')
        self.assertEqual(listitem.mime, 'application/dash+xml')
        self.assertEqual(self.web.requests, [common.LIVE_PLAYLIST_URL])
        self.assertEqual(xbmcgui.notifications, [])

    def test_live_unavailable(self):
        for answer in (HTTPError('u', 403, 'Forbidden', {}, None),
                       b'{"country": "XX", "hls": [], "mpd": []}', b'', b'not json'):
            with self.subTest(answer=answer):
                self.setUp()
                self.web.overrides[common.LIVE_PLAYLIST_URL] = answer
                self.run_plugin('?mode=live')
                self.assertEqual([r[0] for r in xbmcplugin.resolved], [False])
                self.assertEqual(xbmcplugin.ended, [])
                self.assertEqual(len(xbmcgui.notifications), 1)
                self.assertIn('live stream is not available', xbmcgui.notifications[0][1])
                self.assertFalse([m for level, m in xbmc.logged if 'Traceback' in m])

    def test_live_unexpected_error_fails_the_play_request(self):
        original = addon.get_live_mpd_url
        addon.get_live_mpd_url = lambda: 1 / 0
        try:
            self.run_plugin('?mode=live')
        finally:
            addon.get_live_mpd_url = original
        self.assertEqual([r[0] for r in xbmcplugin.resolved], [False])
        self.assertEqual(xbmcplugin.ended, [])
        self.assertIn('Unexpected error', xbmcgui.notifications[0][1])

    def test_news(self):
        items = self.folder('news')
        self.assert_ok()
        self.assertEqual(len(items), 9)
        for i in items:
            self.assertFalse(i['isFolder'])
            self.assertEqual(i['listitem'].properties['IsPlayable'], 'true')
            self.assertTrue(i['url'].endswith('.urlset/master.m3u8'))
            self.assertIn('thumb', i['listitem'].art)

    def test_section_folders(self):
        expected = {'shows': '/shows/', 'doc': 'collection', 'sport': 'collection',
                    'movies': 'collection', 'series': '/movies/'}
        for section, part in expected.items():
            with self.subTest(section=section):
                self.setUp()
                items = self.folder(section)
                self.assert_ok()
                self.assertGreater(len(items), 2)
                for i in items:
                    self.assertTrue(i['isFolder'])
                    query = parse_qs(urlparse(i['url']).query)
                    self.assertEqual(query['mode'], ['folder'])
                    self.assertIn(part, query['foldername'][0])

    def test_collection_items(self):
        items = self.folder('collection:5840')
        self.assert_ok()
        playlist = json_fixture('collection_5840.json')
        self.assertEqual(len(items), len(playlist))
        geo = ['GEOBLOCK_RU' in json.dumps(p['mbr']) for p in playlist]
        self.assertEqual(geo, [True, True, False, False, False])
        for listed, item, russia_only in zip(items, playlist, geo):
            expected = item['title'] + (addon.RUSSIA_ONLY_LABEL if russia_only else '')
            self.assertEqual(listed['listitem'].label, expected)

    def test_stream_material_uses_inputstream_adaptive(self):
        items = self.folder('collection:26')
        self.assert_ok()
        stream = items[0]
        self.assertEqual(stream['url'], json_fixture('stream_1tvch-v1_as_array.json')['mpd'][0])
        self.assertEqual(stream['listitem'].properties['inputstream'], 'inputstream.adaptive')
        self.assertEqual(stream['listitem'].mime, 'application/dash+xml')
        self.assertEqual(len(items), 5)

    def test_external_materials_are_skipped_with_a_note(self):
        playlist = json_fixture('collection_3238.json')[:2]
        external = dict(playlist[1], material_type='external_material', mbr=[],
                        external_embed_link='https://kino.1tv.ru/embed/x')
        self.web.overrides['collection_id=3238'] = json.dumps([playlist[0], external]).encode()
        items = self.folder('collection:3238')
        self.assert_ok()
        self.assertEqual(len(items), 1)
        self.assertEqual(len(xbmcgui.notifications), 1)
        self.assertIn('1 videos play only on an external site', xbmcgui.notifications[0][1])

    def test_show_page_with_several_collections_lists_folders(self):
        items = self.folder('/shows/vremya-pokazhet')
        self.assert_ok()
        self.assertEqual([i['listitem'].label for i in items], ['Выпуски', 'Самое время', 'Время вспомнить'])

    def test_series_page_opens_its_episodes(self):
        items = self.folder('/movies/esenin')
        self.assert_ok()
        self.assertEqual(items[0]['listitem'].label, 'Есенин. 1 серия')
        self.assertEqual(len(items), 10)

    def test_folder_saved_by_old_version(self):
        items = self.folder('/doc/pro-nauku')
        self.assert_ok()
        self.assertEqual(len(items), 5)
        self.assertFalse(items[0]['isFolder'])

    def test_http_403(self):
        self.web.overrides['/news/issue'] = HTTPError('https://www.1tv.ru/news/issue', 403,
                                                      'Forbidden', {}, None)
        self.assertEqual(self.folder('news'), [])
        self.assert_error('HTTP 403', 'region')

    def test_http_403_on_playlist(self):
        self.web.overrides['video_materials.json'] = HTTPError('u', 403, 'Forbidden', {}, None)
        self.folder('collection:607')
        self.assert_error('HTTP 403')

    def test_page_without_expected_element(self):
        self.web.overrides['/sport'] = b'<html><body><h1>Technical works</h1></body></html>'
        self.assertEqual(self.folder('sport'), [])
        self.assert_error('layout has changed')

    def test_next_page_without_shows(self):
        self.web.overrides['/shows'] = html('news_issue').encode('utf-8')
        self.folder('shows')
        self.assert_error('layout has changed', 'No shows')

    def test_empty_json_playlist(self):
        items = self.folder('collection:4422')
        self.assertEqual(items, [])
        self.assertEqual(xbmcplugin.ended, [True])
        self.assertEqual(xbmcgui.notifications[0][2], xbmcgui.NOTIFICATION_INFO)
        self.assertIn('No videos', xbmcgui.notifications[0][1])

    def test_empty_news_playlist(self):
        self.web.overrides['news_id='] = b'[]'
        self.assertEqual(self.folder('news'), [])
        self.assertIn('No videos', xbmcgui.notifications[0][1])

    def test_playlist_that_is_not_a_list(self):
        self.web.overrides['video_materials.json'] = b'{}'
        self.folder('collection:607')
        self.assert_error('layout has changed')

    def test_invalid_json(self):
        self.web.overrides['video_materials.json'] = b'<html>oops</html>'
        self.folder('collection:607')
        self.assert_error('Unexpected error')
        self.assertTrue([m for level, m in xbmc.logged if 'Traceback' in m])

    def test_no_connection(self):
        self.web.overrides['/doc'] = OSError('Network is unreachable')
        self.folder('doc')
        self.assert_error('No connection')

    def test_page_without_videos(self):
        self.web.overrides['/shows/empty'] = html('news_issue').encode('utf-8')
        self.assertEqual(self.folder('/shows/empty'), [])
        self.assertEqual(xbmcplugin.ended, [True])
        self.assertIn('No videos', xbmcgui.notifications[0][1])


class EntryPointTest(WebTestCase):
    def test_addon_py_runs_whatever_name_kodi_gives_it(self):
        import runpy
        argv = sys.argv
        sys.argv = ['plugin://plugin.video.1tv-latest-news/', '5', '']
        try:
            runpy.run_path(os.path.join(ADDON_DIR, 'addon.py'), run_name='kodi_invoked')
        finally:
            sys.argv = argv
        self.assertEqual(len(xbmcplugin.items), 7)
        self.assertEqual(xbmcplugin.ended, [True])


class PluginRunPiFixturesTest(PluginRunTest):
    """The same runs against the pages as the Raspberry Pi received them."""
    source = 'pi'


if __name__ == '__main__':
    unittest.main()
