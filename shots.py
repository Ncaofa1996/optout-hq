"""Headless-Chrome screenshots and page text, used for proof snapshots and the
assisted exposure check. Runs Chrome as a subprocess; no third-party packages."""

import ipaddress
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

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


def refusal(url, sites=None):
    """Why this address is not opened, or None. Chrome runs on your computer, so it
    could reach your router or this app; it only gets public pages, and only from
    `sites` when they are given. Where a page redirects to is not checked."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or '').rstrip('.')
        port = parts.port
    except ValueError:
        return 'That is not a web address.'
    if parts.scheme not in ('http', 'https') or parts.username is not None or port not in (None, 80, 443) or '.' not in host:
        return 'Only ordinary public web pages can be opened.'
    if sites is not None and not any(host == site or host.endswith('.' + site) for site in sites):
        return 'That page is not on this broker\'s own site.'
    try:
        found = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            found = {ipaddress.ip_address(item[4][0].split('%')[0])
                     for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        except (OSError, ValueError):
            return None          # no such name from here: Chrome will say so
    if not all(address.is_global for address in found):
        return 'That address leads to a private network.'
    return None


def chrome():
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    return shutil.which('google-chrome') or shutil.which('chromium')


def _run(args, timeout=45):
    try:
        out = subprocess.run(args, capture_output=True, timeout=timeout)
        return out.returncode, out.stdout.decode('utf-8', 'replace'), out.stderr.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        return 124, '', 'timeout'
    except OSError as problem:
        return 127, '', str(problem)


def _clean_html(html):
    text = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', html, flags=re.S | re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    return ' '.join(text.split())


def capture(url, out_path, width=1280, height=1500, budget_ms=8000):
    """Screenshot one URL. Returns {ok, path, error}."""
    refused = refusal(url)
    if refused:
        return {'ok': False, 'error': refused}
    exe = chrome()
    if not exe:
        return {'ok': False, 'error': 'Chrome or Chromium not found on this machine'}
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    profile_dir = tempfile.mkdtemp(prefix='optout-hq-chrome-')
    args = [exe, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
            '--user-data-dir=' + profile_dir, f'--window-size={width},{height}',
            f'--virtual-time-budget={budget_ms}', '--screenshot=' + str(out_path), url]
    code, _, err = _run(args)
    shutil.rmtree(profile_dir, ignore_errors=True)
    if code == 0 and out_path.exists() and out_path.stat().st_size > 0:
        return {'ok': True, 'path': str(out_path)}
    return {'ok': False, 'error': (err or 'screenshot failed').strip()[-300:]}


def page_text(url, budget_ms=8000):
    """Rendered page text (JS executed) for the exposure check. Returns {ok, text, blocked, error}."""
    refused = refusal(url)
    if refused:
        return {'ok': False, 'text': '', 'blocked': False, 'error': refused}
    exe = chrome()
    if not exe:
        return {'ok': False, 'text': '', 'blocked': False, 'error': 'Chrome or Chromium not found'}
    profile_dir = tempfile.mkdtemp(prefix='optout-hq-chrome-')
    args = [exe, '--headless=new', '--disable-gpu', '--no-first-run', '--user-data-dir=' + profile_dir,
            f'--virtual-time-budget={budget_ms}', '--dump-dom', url]
    code, html, err = _run(args)
    shutil.rmtree(profile_dir, ignore_errors=True)
    text = _clean_html(html)
    lowered = (text + ' ' + html).lower()
    blocked = any(marker in lowered for marker in BLOCK_MARKERS)
    return {'ok': code == 0 and bool(text), 'text': text, 'blocked': blocked,
            'error': '' if code == 0 else (err or 'failed').strip()[-200:]}
