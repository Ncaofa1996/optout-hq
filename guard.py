"""The only way out for the app's own browser: a small proxy on this computer that
connects to public addresses and nothing else.

Chrome runs on your computer, so a page could send it to your router, another
device or this app, by a redirect, a frame, a script or a name that points
inside. Checking the first address catches none of those. Here every connection
is checked, and made to the very address that was checked."""

import ipaddress
import re
import select
import socket
import socketserver
import threading
import urllib.parse

PORTS = (80, 443)


class Refused(Exception):
    pass


def public_addresses(host):
    """The addresses of a host name. Refused when any of them is private; OSError when there are none."""
    try:
        found = [ipaddress.ip_address(host.strip('[]'))]
    except ValueError:
        found = [ipaddress.ip_address(item[4][0].split('%')[0])
                 for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]
    if any(not address.is_global or address.is_multicast for address in found):
        raise Refused(f'{host} is a private address')
    return [str(address) for address in found]


def connect(host, port):
    if port not in PORTS:
        raise Refused(f'{host}:{port} is not an ordinary web address')
    problem = OSError('no address for ' + host)
    for address in public_addresses(host):
        try:
            return socket.create_connection((address, port), timeout=15)
        except OSError as failed:
            problem = failed
    raise problem


def _split(address, port):
    parts = urllib.parse.urlsplit('//' + address)
    return parts.hostname or '', parts.port or port


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        """One connection. A refusal just closes it, so Chrome shows an error page and never a page of ours."""
        try:
            self.request.settimeout(30)
            head = b''
            while b'\r\n\r\n' not in head:
                part = self.request.recv(65536)
                if not part or len(head) > 200000:
                    return
                head += part
            head, rest = head.split(b'\r\n\r\n', 1)
            lines = head.decode('latin-1').split('\r\n')
            method, target, _ = lines[0].split(' ', 2)
            if method == 'CONNECT':
                host, port = _split(target, 443)
                hello = rest
            else:
                parts = urllib.parse.urlsplit(target)
                if parts.scheme != 'http':
                    return
                host, port = _split(parts.netloc, 80)
                path = urllib.parse.urlunsplit(('', '', parts.path or '/', parts.query, ''))
                kept = [line for line in lines[1:] if not re.match(r'(proxy-|connection:|keep-alive:)', line, re.I)]
                hello = '\r\n'.join([f'{method} {path} HTTP/1.1', *kept, 'Connection: close', '', '']).encode('latin-1') + rest
            try:
                away = self.server.connect(host, port)
            except Refused:
                self.server.refused.append(host)
                return
            with away:
                if method == 'CONNECT':
                    self.request.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                away.sendall(hello)
                self._relay(away)
        except (OSError, ValueError):
            pass

    def _relay(self, away):
        ends = {self.request: away, away: self.request}
        while True:
            ready, _, _ = select.select(list(ends), [], [], 60)
            if not ready:
                return
            for end in ready:
                data = end.recv(65536)
                if not data:
                    return
                ends[end].sendall(data)


class Guard(socketserver.ThreadingTCPServer):
    """`with Guard() as guard:` then give Chrome guard.flags. guard.refused lists the hosts it kept Chrome from."""
    daemon_threads = True
    block_on_close = False

    def __init__(self):
        super().__init__(('127.0.0.1', 0), _Handler)
        self.refused = []
        self.connect = connect

    @property
    def flags(self):
        return [f'--proxy-server=http://127.0.0.1:{self.server_address[1]}',
                '--proxy-bypass-list=<-loopback>',      # Chrome would otherwise go to this computer directly
                '--force-webrtc-ip-handling-policy=disable_non_proxied_udp']

    def handle_error(self, request, client_address):
        pass

    def __enter__(self):
        threading.Thread(target=self.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.shutdown()
        self.server_close()
