"""Headless-Chrome screenshots and page text, used for proof snapshots and the
assisted exposure check. Runs Chrome as a subprocess; no third-party packages."""

import base64
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

import guard

ROOT = Path(__file__).resolve().parent
SHOTS_DIR = ROOT / 'data' / 'shots'
CHROME_CANDIDATES = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
]

BLOCK_MARKERS = ('just a moment', 'verify you are human', 'captcha', 'access denied', 'attention required',
                 'checking your browser', 'cf-chl', 'enable javascript and cookies')
BLOCK_STATUS = (401, 403, 407, 429, 503)


def on_site(host, sites):
    return any(host == site or host.endswith('.' + site) for site in sites)


def refusal(url, sites=None):
    """Why this address is not opened, or None: a quick answer before Chrome starts.
    guard.py checks every connection the page then makes, and look() where it ended up."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or '').rstrip('.')
        port = parts.port
    except ValueError:
        return 'That is not a web address.'
    if parts.scheme not in ('http', 'https') or parts.username is not None or port not in (None, 80, 443) or '.' not in host:
        return 'Only ordinary public web pages can be opened.'
    if sites is not None and not on_site(host, sites):
        return 'That page is not on this broker\'s own site.'
    try:
        guard.public_addresses(host)
    except guard.Refused:
        return 'That address leads to a private network.'
    except (OSError, ValueError):
        return None              # no such name from here: Chrome will say so
    return None


def chrome():
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    return shutil.which('google-chrome') or shutil.which('chromium')


# Chrome talks to its owner over file numbers 3 and 4. This small start-up step
# puts our two pipes there and then becomes Chrome.
_START = ('import os, sys; a, b = os.dup(int(sys.argv[1])), os.dup(int(sys.argv[2])); '
          'a, b = (os.dup(a) if a < 5 else a), (os.dup(b) if b < 5 else b); '
          'os.dup2(a, 3); os.dup2(b, 4); os.execv(sys.argv[3], sys.argv[3:])')


class _Browser:
    """One headless Chrome, steered through a private pipe that nothing else on the computer can use."""

    def __init__(self, exe, flags, seconds):
        self.until = time.monotonic() + seconds
        self.profile = tempfile.mkdtemp(prefix='optout-hq-chrome-')
        self.buffer, self.number, self.events, self.session = b'', 0, [], None
        read_end, self.out = os.pipe()
        self.into, write_end = os.pipe()
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-c', _START, str(read_end), str(write_end), exe, '--headless=new', '--disable-gpu',
                 '--hide-scrollbars', '--no-first-run', '--remote-debugging-pipe', '--user-data-dir=' + self.profile, *flags],
                pass_fds=(read_end, write_end), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            os.close(self.out), os.close(self.into)
            shutil.rmtree(self.profile, ignore_errors=True)
            raise
        finally:
            os.close(read_end), os.close(write_end)

    def close(self):
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except OSError:
            pass
        self.process.wait()
        os.close(self.out), os.close(self.into)
        shutil.rmtree(self.profile, ignore_errors=True)

    def _next(self, until):
        while b'\0' not in self.buffer:
            left = until - time.monotonic()
            if left <= 0 or not select.select([self.into], [], [], left)[0]:
                return None
            part = os.read(self.into, 1 << 20)
            if not part:
                raise OSError('Chrome closed unexpectedly')
            self.buffer += part
        message, self.buffer = self.buffer.split(b'\0', 1)
        return json.loads(message)

    def ask(self, method, **params):
        self.number += 1
        message = {'id': self.number, 'method': method, 'params': params}
        if self.session:
            message['sessionId'] = self.session
        data = json.dumps(message).encode() + b'\0'
        while data:
            data = data[os.write(self.out, data):]
        while True:
            reply = self._next(self.until)
            if reply is None:
                raise OSError('The page took too long')
            if reply.get('id') == self.number:
                if 'error' in reply:
                    raise OSError(reply['error'].get('message', 'Chrome refused'))
                return reply['result']
            if 'method' in reply:
                self.events.append(reply)

    def wait(self, method, seconds):
        until = min(self.until, time.monotonic() + seconds)
        while not any(event['method'] == method for event in self.events):
            event = self._next(until)
            if event is None:
                return False
            if 'method' in event:
                self.events.append(event)
        return True


def look(url, out_path, sites=None, seconds=45, settle=3):
    """Open one page once and keep its picture and its text, so both show the same thing.
    Returns {ok, blocked, text, url, status, path, error}. With `sites`, a page that
    ends up on any other site is refused and no picture of it is kept."""
    result = {'ok': False, 'blocked': False, 'text': '', 'url': url, 'status': None, 'path': None, 'error': ''}
    result['error'] = refusal(url, sites) or ''
    exe = chrome()
    if not result['error'] and not exe:
        result['error'] = 'Chrome or Chromium not found on this machine'
    if result['error']:
        return result
    try:
        with guard.Guard() as gate:
            browser = _Browser(exe, [*gate.flags, '--window-size=1280,1500'], seconds)
            try:
                return _look(browser, gate, url, Path(out_path), sites, settle, result)
            finally:
                browser.close()
    except (OSError, ValueError, KeyError) as problem:
        return {**result, 'ok': False, 'error': str(problem)[-300:] or 'The page could not be opened'}


def _look(browser, gate, url, out_path, sites, settle, result):
    target = browser.ask('Target.createTarget', url='about:blank')['targetId']
    browser.ask('Browser.setDownloadBehavior', behavior='deny')
    browser.session = browser.ask('Target.attachToTarget', targetId=target, flatten=True)['sessionId']
    for part in ('Page', 'Network'):
        browser.ask(part + '.enable')
    opened = browser.ask('Page.navigate', url=url)
    if not opened.get('errorText'):
        browser.wait('Page.loadEventFired', 25)
        browser.wait('(quiet)', settle)         # let its scripts finish, and any redirect they make

    def where():
        """Refuse error pages and other sites. Asked again after the picture, in case the page moved on."""
        frame = browser.ask('Page.getFrameTree')['frameTree']['frame']
        if opened.get('errorText') or frame.get('unreachableUrl') or not frame['url'].startswith(('http://', 'https://')):
            if gate.refused:
                raise OSError('The page tried to open a private address, so it was stopped.')
            raise OSError('The page could not be opened: ' + (opened.get('errorText') or 'no answer'))
        host = urllib.parse.urlsplit(frame['url']).hostname or ''
        if sites is not None and not on_site(host, sites):
            raise OSError(f'The page sent the browser to {host}, which is not on this broker\'s record.')
        return frame

    frame = where()
    page = browser.ask('Runtime.evaluate', returnByValue=True, expression=(
        '({text: (document.body ? document.body.innerText : "").slice(0, 500000),'
        ' html: document.documentElement.outerHTML.slice(0, 2000000)})'))['result']['value']
    picture = base64.b64decode(browser.ask('Page.captureScreenshot', format='png')['data'])
    if where()['loaderId'] != frame['loaderId']:
        raise OSError('The page changed while it was being read. Try again.')
    answers = [e['params'] for e in browser.events if e['method'] == 'Network.responseReceived'
               and e['params'].get('type') == 'Document' and e['params'].get('loaderId') == frame['loaderId']]
    status = answers[-1]['response']['status'] if answers else None
    text = ' '.join(page['text'].split())
    lowered = (text + ' ' + page['html']).lower()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(picture)
    result.update(ok=bool(text), text=text, url=frame['url'], status=status, path=str(out_path),
                  blocked=status in BLOCK_STATUS or any(marker in lowered for marker in BLOCK_MARKERS),
                  error='' if text else 'The page was empty')
    return result
