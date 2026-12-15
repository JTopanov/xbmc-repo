"""Minimal stand-in for Kodi's xbmcgui module (tests only)."""
NOTIFICATION_INFO, NOTIFICATION_WARNING, NOTIFICATION_ERROR = 'info', 'warning', 'error'
notifications = []


class ListItem(object):
    def __init__(self, label='', label2='', path='', offscreen=False):
        self.label = label
        self.properties = {}
        self.art = {}
        self.mime = None
        self.content_lookup = True

    def setLabel(self, label):
        self.label = label

    def getLabel(self):
        return self.label

    def setProperty(self, key, value):
        self.properties[key] = value

    def setArt(self, art):
        self.art.update(art)

    def setMimeType(self, mime):
        self.mime = mime

    def setContentLookup(self, enable):
        self.content_lookup = enable


class Dialog(object):
    def notification(self, heading, message, icon=NOTIFICATION_INFO, time=5000, sound=True):
        notifications.append((heading, message, icon))


def reset():
    del notifications[:]
