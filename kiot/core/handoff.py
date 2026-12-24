# KIOT - KiCad OrCAD Tool
# Copyright (C) 2026  Snieffy
# GNU General Public License version 3 or later: see LICENSE.
"""
kiot/core/handoff.py -- The KIOT window and the KIOT Viewer handing files to each other (as KIUT's)

- One KIOT window. Started while one is open (by hand, a file association, the viewer's "Open in
  Converter"), KIOT hands its files to the open window, which comes to the front, and ends.
- Viewers, as many as wanted; the window has one of its own: the viewer that last sent it a
  design, else the one it started last. Its "Open in Viewer" shows the design there; when that
  viewer is closed it starts a new one. Other viewers are never touched.

Each listens, while it runs, on a local channel: the window on WINDOW, each viewer on one of its
own (viewer_channel(id)). A named pipe on Windows, a socket file on Linux and macOS (Python's
multiprocessing.connection); per user and per KIOT folder, guarded by a key in a file only the
user can read. Messages are JSON texts, never pickled objects.

    Listener(channel, handle).start() / .stop()       handle(paths, sender, options) -> reply
    offer(channel, paths, sender, options)            the reply, or None (no one listens)

A message names files (none: only to the front), from a viewer its own channel id, and to a viewer
what the window has set for the design ({'folder', 'subfolders', 'parts'}). Replies: OPENED, SHOWN
(shown already: only brought to the front), BUSY (the window is converting), or an error text.
"""
import getpass
import hashlib
import json
import os
import secrets
import sys
import tempfile
import threading
import uuid
from multiprocessing.connection import Client, Listener as _MPListener

from kiot import APP_DIR

WINDOW = 'window'
OPENED, SHOWN, BUSY = 'opened', 'shown', 'busy'
REPLY_TIMEOUT = 5.0             # seconds an open window may take to answer


def viewer_channel(viewer_id):
    return f'viewer-{viewer_id}'


def new_viewer_id():
    return uuid.uuid4().hex[:12]


def _tag():
    """This user's and this KIOT folder's part of the channels' names."""
    try:
        user = getpass.getuser()
    except Exception:                       # no user name to be had: one channel for all
        user = 'user'
    return hashlib.sha256(f'{user}|{str(APP_DIR).lower()}'.encode('utf-8')).hexdigest()[:12]


def address(channel):
    if sys.platform == 'win32':
        return rf'\\.\pipe\kiot-{channel}-{_tag()}'
    return os.path.join(tempfile.gettempdir(), f'kiot-{channel}-{_tag()}.sock')


def _key():
    """The channels' key: a file in the temporary folder, readable by its user only, made when
    missing."""
    path = os.path.join(tempfile.gettempdir(), f'kiot-{_tag()}.key')
    try:
        with open(path, 'rb') as f:
            data = f.read()
        if len(data) >= 32:
            return data
    except OSError:
        pass
    data = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    return data


def same_file(a, b):
    try:
        return bool(a and b) and os.path.samefile(a, b)
    except OSError:
        return False


def same_files(a, b):
    return len(a) == len(b) and all(same_file(x, y) for x, y in zip(a, b))


class Listener:
    """The receiving side: handle(paths, sender, options) is called for every message, in the
    listening thread -- the program hands it to its own thread -- and returns the reply."""

    def __init__(self, channel, handle):
        self.channel, self.handle = channel, handle
        self._mp = None

    def start(self):
        """Listening; False when the channel is someone's already (or can't be had)."""
        if _send(self.channel, {'do': 'ping'}, 1.0) == 'pong':
            return False                    # one is listening already (a pipe name can be had twice)
        addr = address(self.channel)
        try:
            if sys.platform != 'win32' and os.path.exists(addr):
                os.unlink(addr)             # left by a program that ended without closing it
            self._mp = _MPListener(addr, authkey=_key())
        except OSError:
            return False
        threading.Thread(target=self._serve, daemon=True).start()
        return True

    def _serve(self):
        while self._mp is not None:
            try:
                conn = self._mp.accept()
            except Exception:
                continue
            try:
                m = json.loads(conn.recv_bytes().decode('utf-8'))
                if m.get('do') == 'ping':
                    reply = 'pong'
                else:
                    try:
                        reply = self.handle([str(p) for p in m.get('paths', [])], m.get('sender'),
                                            m.get('options') or {})
                    except Exception as e:
                        reply = f'error: {e}'
                conn.send_bytes(reply.encode('utf-8'))
            except Exception:
                pass
            finally:
                conn.close()

    def stop(self):
        mp, self._mp = self._mp, None
        if mp is not None:
            try:
                mp.close()
            except Exception:
                pass


def _send(channel, msg, timeout):
    try:
        conn = Client(address(channel), authkey=_key())
    except Exception:
        return None
    try:
        conn.send_bytes(json.dumps(msg).encode('utf-8'))
        return conn.recv_bytes().decode('utf-8') if conn.poll(timeout) else None
    except Exception:
        return None
    finally:
        conn.close()


def offer(channel, paths, sender=None, options=None):
    """Files (none: only to the front) offered on a channel: the reply, or None when no one
    answers. On Windows the offering program, the one in front, allows the other to come to the
    front."""
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY
        except Exception:
            pass
    return _send(channel, {'do': 'open', 'paths': [os.path.abspath(p) for p in paths], 'sender': sender,
                           'options': options or {}}, REPLY_TIMEOUT)
