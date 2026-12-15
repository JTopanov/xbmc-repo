"""Minimal stand-in for Kodi's xbmcplugin module (tests only)."""
items = []
ended = []
content = []


def addDirectoryItem(handle, url, listitem, isFolder=False, totalItems=0):
    items.append({'handle': handle, 'url': url, 'listitem': listitem, 'isFolder': isFolder})
    return True


def endOfDirectory(handle, succeeded=True, updateListing=False, cacheToDisc=True):
    ended.append(succeeded)


def setContent(handle, value):
    content.append(value)


def reset():
    del items[:]
    del ended[:]
    del content[:]
