"""Minimal stand-in for Kodi's xbmcplugin module (tests only)."""
items = []
ended = []
content = []
resolved = []
cached = []


def addDirectoryItem(handle, url, listitem, isFolder=False, totalItems=0):
    items.append({'handle': handle, 'url': url, 'listitem': listitem, 'isFolder': isFolder})
    return True


def endOfDirectory(handle, succeeded=True, updateListing=False, cacheToDisc=True):
    ended.append(succeeded)
    cached.append(cacheToDisc)


def setResolvedUrl(handle, succeeded, listitem):
    resolved.append((succeeded, listitem))


def setContent(handle, value):
    content.append(value)


def reset():
    del items[:]
    del ended[:]
    del content[:]
    del resolved[:]
    del cached[:]
