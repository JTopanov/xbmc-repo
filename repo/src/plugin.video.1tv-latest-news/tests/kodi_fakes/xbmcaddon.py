"""Minimal stand-in for Kodi's xbmcaddon module (tests only)."""
settings = {'video_res': 'HD'}
INFO = {'id': 'plugin.video.1tv-latest-news', 'name': '1tv Channel'}


class Addon(object):
    def __init__(self, addon_id=None):
        pass

    def getAddonInfo(self, key):
        return INFO.get(key, '')

    def getSetting(self, key):
        return settings.get(key, '')
