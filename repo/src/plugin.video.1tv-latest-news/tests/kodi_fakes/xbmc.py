"""Minimal stand-in for Kodi's xbmc module (tests only)."""
LOGDEBUG, LOGINFO, LOGWARNING, LOGERROR, LOGFATAL = 0, 1, 2, 3, 4
logged = []


def log(msg, level=LOGDEBUG):
    logged.append((level, msg))


def reset():
    del logged[:]
