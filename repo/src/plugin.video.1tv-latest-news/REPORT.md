# plugin.video.1tv-latest-news: live test and fix report (2.2.0 → 2.3.2)

Date of all measurements: 2026-12-15. Laptop and Raspberry Pi (LibreELEC 12.0.2, Kodi 21)
are both seen by 1tv.ru as Bulgaria: `www.1tv.ru/current_geo_region_code` → `22`,
`stream.1tv.ru` playlist → `"country":"BG"`.

## Summary per section

| Section | Status | Evidence |
|---|---|---|
| News | **works** | `/news/issue` 200 (both); latest release → `video_materials.json?news_id=561645` → 9 items; HLS `…_,3800,.mp4.urlset/master.m3u8` → 206 `application/vnd.apple.mpegurl` from laptop and Pi |
| Shows | **works** | `/shows?all` → 301 → `/shows/all` 200; 200 shows listed; show pages open their collections (e.g. Поле чудес: Выпуски, Фрагменты); sample episodes 206 from both |
| Films | **works, some videos blocked** | `/movies/vse-filmy` 200; 3 collections; normal films 206. Films whose file name contains `GEOBLOCK_RU` (3 of 42 in "Фильмы в один клик", e.g. «Паркет») are redirected to a "not available in your region" clip (see below) |
| Doc | **works** | `/doc` 200; 11 topic collections; samples 206 from both |
| Series | **works** (some episodes external) | `/movies/serialy-1` 200 + `api.1tv.ru/www/v1/collection/5839` 200 → 84 series; e.g. «Участок» 12 episodes, 206. Some series publish later episodes only on `kino.1tv.ru` (`external_material`, e.g. «Мосгаз» 2–8); these are skipped with a notification. One run on the Pi hit a 20 s read timeout; three reruns took 1.1–1.6 s |
| Sport | **works, some videos blocked** | `/sport?all` 200; 6 video collections; figure skating etc. 206; full match recordings marked `GEOBLOCK_RU` (3 of 48 in "Записи трансляций") are redirected to the region placeholder |
| Прямой эфир (new in 2.3.1) | **works (played in Kodi)** | Root-menu item, resolved when played: `stream.1tv.ru/api/playlist/1tvch-v1_as_array.json` (the source of `www.1tv.ru/live`, page 200) → `cdn2.1internet.tv/dash-live2/…/1tvdash.mpd` 200, no DRM, played via InputStream Adaptive. On the Pi with Kodi's Python: resolved in 0.2 s, no traceback |
| Live/DVR items (`stream_material`) | **works (manifest + segments reachable)** | 2.2.0's `https://edge2.1internet.tv/dash-live11/…/1tvdash.mpd`: connection timeout (laptop) / `Failed to connect … port 443` (Pi). New: manifest from `stream.1tv.ru/api/playlist/1tvch-v1_as_array.json` → MPD 200, no DRM, init + media segment 206 from both |

**In Kodi itself (task F): works.** JSON-RPC at `http://kodi:8088/jsonrpc` answers **HTTP 401**
(credentials needed), so instead you enabled 2.3.0 in Kodi and opened all six sections
(14:26–14:31): they worked as expected. kodi.log for that session:
- 11 lines from the add-on: 3 info, 8 warnings, **no error, no traceback**. The warnings are
  `Cannot build HLS link, using the file: //balancer-vod.1tv.ru/promorolik/2014/08/DOC-….mp4`
  (old promo clips without a bitrate in the name; the direct mp4 answers 206 `video/mp4`).
- Playback: live DASH (`cdn2.1internet.tv/dash-live2/…/1tvdash.mpd`, 14:26:11), then news,
  show and series HLS `…urlset` links, each playing to `eof`. An InputStream Adaptive
  `Timeout was reached(28)` on the live MPD at 14:26:52 was a background manifest refresh of
  the live stream after you had switched to a news video (14:26:37); not an add-on error.
- The 559 tracebacks in kodi.log all come from `plugin.video.youtube` and
  `script.module.requests`/`urllib3`, none from this add-on.

2.3.1 (with the live item) was then copied over it: `CAddonMgr::FindAddons:
plugin.video.1tv-latest-news v2.3.1 installed`, still enabled (`Addons33.db enabled = 1`,
read read-only). Root menu and `?mode=live` were run on the Pi with `/usr/bin/python3` and the
fake Kodi modules (no traceback). In Kodi, however, the menu still showed only the six
sections: kodi.log had no run of the add-on after the update and Kodi had written no new
`__pycache__`, so Kodi was showing its cached copy of the 2.3.0 main menu. 2.3.2 marks the
main menu as not cacheable and logs `Main menu, version …` each time it is built, so the
log shows which version Kodi ran.

2.3.2 did not appear either, even after disabling and enabling the add-on; after **you
restarted Kodi** (14:46) the menu showed *Прямой эфир* and the live channel played. kodi.log:
`Main menu, version 2.3.2` → `VideoPlayer::OpenFile: plugin://plugin.video.1tv-latest-news/?mode=live`
→ `inputstream.adaptive: Manifest successfully parsed (… Streams in first period: 3, Type: live)`,
1920x1080 H.264 + AAC stereo, no error, no traceback. Two harmless warnings from InputStream
Adaptive: `manifest_type` property deprecated (it detects DASH itself from Kodi 22; kept for
Kodi 19/20) and `<UTCTiming> not supported`. Right after the restart, before the network
was up (clock not yet synced, logged as 2024-02-27), one start of the live item failed
cleanly: `Name or service not known` → notification "The live stream is not available now",
no traceback. Lesson: after replacing a Python add-on of the same id, Kodi 21 may need a restart
before it shows the new menu.

## What was broken and why (task B)

1tv.ru is now a Next.js application. All page data is embedded as React Server Component
rows in `<script>self.__next_f.push([1,"…"])</script>`. None of the markers 2.2.0 used exist
on any of the five pages (laptop and Pi, checked in `tests/test_addon.py::OldAssumptionsTest`):

| Assumption in 2.2.0 | news/issue | shows?all | doc | sport?all | movies/vse-filmy |
|---|---|---|---|---|---|
| `div[data-playlist-url]` | gone | – | – | gone | gone |
| `section.archive` → `/shows/<slug>` | – | gone | – | – | – |
| `header#page-title` → `/doc/…`, `/sport/…` | – | – | gone | gone | – |
| `div.secondary_submenu_wrapper` | – | – | – | – | gone |
| `a[href*="collection_id="]` | – | – | gone | – | – |

Result of the unchanged 2.2.0 parsers on the fixtures: news and movies raise
"layout has changed"; shows, doc, sport and series silently show **empty folders**.

Where the data is now:
- Collections: RSC objects `{"title": "Выпуски", "collection": 879, "data": {"data": [{"type": "video", "href": …}]}}`
  (topic pages: `{"collectionId": 209, "items": […]}`).
- Playlists: the site's own player (`static.1tv.ru/eump/initializers/public_vod.js`) still loads
  `https://www.1tv.ru/video_materials.json?collection_id=<id>` / `?news_id=<id>`: same JSON
  as before (`title`, `material_type`, `mbr[{name,src}]`, `poster`, `stream_begin_at`).
- Shows list: RSC objects `{"id": 48, "title": "Поле чудес", "href": "/shows/pole-chudes"}`.
- News: `{"release": …, "fragments": [{"id": 561645, …}]}`.
- Series list: collection 5839 of `switching` items; only 12 are embedded, all 84 come from
  `https://api.1tv.ru/www/v1/collection/5839?types=switching&page=1&per_page=100`.
- Live: `stream.1tv.ru/api/playlist/1tvch-v1_as_array.json` → `{"mpd": [...], "hls": [...]}`.
  The HLS links there need a player session (`403 Error parse session or old session`); the
  DASH links work without one.

## JSON and URL checks (task C)

- Fields used by addon.py are all present. `mbr[].src` looks like
  `//balancer-vod.1tv.ru/video/multibitrate/video/2026/12/15/<uuid>_HD-news-…_3800.mp4`.
- `get_url_for_item()` turns that into `https://…_,3800,.mp4.urlset/master.m3u8`: correct
  (206, valid `#EXTM3U`, also for every item in the JSON fixtures, see tests).
- Bug fixed: `check_resolution()` chose by index. 11 of 42 films have only `sd, ld`;
  with the setting SD it played LD. It now chooses by `mbr[].name`.
- Bug fixed: `stream_material` used the dead `edge2` host, and `?e=<stream_begin_at>` does
  not seek (the server returns the same MPD for any `e`). Such items now play the live
  channel with its DVR window, starting at the live edge.
- New item type `external_material` (episode hosted on `kino.1tv.ru`; `sources` is only a
  trailer): skipped, the user gets a notification with the count.

## Media checks (task D): 1 KB ranged GET, same result from laptop and Pi

```
news     В центре внимания энергетика и инновации      206 application/vnd.apple.mpegurl
shows    Дочь Зои Федоровой скрывала имя убийцы матери 206 application/vnd.apple.mpegurl
movies   Аниматор. Художественный фильм                206 application/vnd.apple.mpegurl
movies   Паркет … [только в России]                    206 after 2 redirects => REGION PLACEHOLDER
doc      «Любимые куклы взрослых»                      206 application/vnd.apple.mpegurl
series   Участок. 1 серия / 2 серия                    206 application/vnd.apple.mpegurl
sport    Пары. Произвольная программа. Омск            206 application/vnd.apple.mpegurl
sport    Россия — Казахстан … [только в России]        206 after 2 redirects => REGION PLACEHOLDER
live     stream API MPD (1tv-live-gcore.servicecdn.ru) 206
live     2.2.0 edge2.1internet.tv/dash-live11          no connection (timeout / port 443 refused)
```

How the region block looks (Pi, `…20261213_Hokkey2_GEOBLOCK_RU__950.mp4`):
`301 Location: …/2022/04/26/92e9440e-…_1920_1080region_950.mp4` → `302` → `206`.
No 403/451: the CDN substitutes a short "not available in your region" clip, and the
playlist's own `sources` already point at that clip. Pages and JSON are never blocked.
Nothing was done to get around it.

## What changed (commits in this repo)

- `common.py`: `NextPageParser` (reads RSC rows with `html.parser` + `json`),
  `CollectionPageParser` (video collections of a page, in page order; `own` marks
  collections under the page's path), playlist URL helpers.
- `news.py`, `shows.py`, `doc.py`, `sport.py`, `movies.py`, `series.py`: rewritten on top
  of these; standard library only.
- `addon.py` → `plugin.py` (addon.py is now only the entry point that calls `main()`): new routing (`collection:<id>` folders; any `/…` page, so folders saved by
  older versions still open); single collection opens directly, several become folders;
  quality by name; live MPD from the stream API; `[только в России]` on `GEOBLOCK_RU`
  items; info notifications for empty playlists and external-only videos; code in `main()`
  so tests can import it without running the plugin.
- 2.3.1: *Прямой эфир* first in the main menu. A playable item `?mode=live`, resolved with
  `setResolvedUrl` when played (so the link is fresh and the menu loads without network), DASH
  via InputStream Adaptive; a failed play request ends with `setResolvedUrl(False)` plus a
  notification instead of `endOfDirectory`.
- 2.3.2: main menu built with `endOfDirectory(cacheToDisc=False)` and logged; the empty
  `fanart.jpg` and its `<fanart>` entry in addon.xml removed (your decision).
- Version 2.3.2, `changelog.txt`.
- `tests/`: 80 unittest tests (incl. live menu item, live resolve, live API 403 / no DASH /
  empty / invalid JSON, unexpected error during play) (parsers on laptop and Pi fixtures, `get_url_for_item`,
  `check_resolution`, live MPD, HTTP 403, page without the expected element, empty and
  invalid JSON, no connection). Run: `python -m unittest discover -s tests -v`.
- Release zip built with `git archive` (tests excluded):
  `C:\Temp\plugin.video.1tv-latest-news-2.2.0\plugin.video.1tv-latest-news-2.3.2.zip`.

Behaviour changes you may notice: Films, Doc and Sport now open a list of collections
first (the site no longer has one "all films" playlist); shows with several collections
open as folders.

## Decisions

1. **Region block** (decided: keep). About 6% of films and the full sport recordings play a
   "not available in your region" clip in Bulgaria; they stay listed, labelled
   `[только в России]`. Getting around it is not an option.
2. **`fanart.jpg`** (decided: remove). It was an empty 0-byte file; removed in 2.3.2.
3. Series that publish episodes only on kino.1tv.ru show the free episodes only.

## State of the Pi

- Installed: `/storage/.kodi/addons/plugin.video.1tv-latest-news` = **2.3.2** (git commit of
  this repo, without tests), **enabled** (you enabled it; the updates kept it enabled).
  Registered via `kodi-send --action="UpdateLocalAddons"`.
- Before the add-on was first installed, it did not exist (no folder, no `addon_data`), so
  there was nothing to back up then.
- Backup of the 2.3.0 you tested, taken before installing 2.3.1 and 2.3.2:
  `/storage/plugin.video.1tv-latest-news.bak-20261215/`.
- Nothing else was changed: no restart, no settings, no other add-ons. Temporary test files
  (in the add-on folder, and `/tmp/live_mpd_url` for the live check) were removed again.
- Go back to 2.3.0:
  `ssh -i ~/.ssh/id_ed25519 root@kodi 'rm -rf /storage/.kodi/addons/plugin.video.1tv-latest-news && cp -a /storage/plugin.video.1tv-latest-news.bak-20261215 /storage/.kodi/addons/plugin.video.1tv-latest-news && kodi-send --action="UpdateLocalAddons"'`
  (Kodi may need a restart to notice a lower version number.)
- Remove the add-on completely (the state before this work):
  `ssh -i ~/.ssh/id_ed25519 root@kodi 'rm -rf /storage/.kodi/addons/plugin.video.1tv-latest-news && kodi-send --action="UpdateLocalAddons"'`
