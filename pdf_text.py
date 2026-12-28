"""The words in a PDF, line by line, with the standard library only.

Enough for reports a web page was printed to: compressed streams, embedded fonts with a
table that says which letter each code is, and drawings inside drawings. Pictures are not
read. Anything it cannot read gives no text, and the app then asks for the text instead."""

import base64
import re
import time
import unicodedata
import zlib

LIMIT_STREAM = 8_000_000         # one unpacked stream; a real page needs a small part of this
LIMIT_TOTAL = 100_000_000
LIMIT_OBJECTS = 200_000
LIMIT_ITEMS = 200_000            # in one list or dictionary
LIMIT_STRING = 1_000_000         # one piece of text
LIMIT_PIECES = 500_000           # pieces of text in the whole report
LIMIT_KEPT = 10_000              # drawing states put aside at once
LIMIT_FILTERS = 4                # how often one stream may be packed
SECONDS = 15


class Unreadable(ValueError):
    pass


class Ref(tuple):
    """A pointer to another object: (number,)."""


class Name(str):
    pass


class Word(bytes):
    """An instruction, such as Tj. Plain bytes are text."""


_SPACE = b'\0\t\n\f\r '
_BLANK = re.compile(rb'(?:[\0\t\n\f\r ]+|%[^\r\n]*)*')
_OCTAL = re.compile(rb'[0-7]{1,3}')
_TOKEN = re.compile(rb'[^\0\t\n\f\r ()<>\[\]{}/%]+')
_REF = re.compile(rb'(\d{1,10})[\0\t\n\f\r ]+\d{1,5}[\0\t\n\f\r ]+R(?![A-Za-z])')
_NUMBER = re.compile(rb'[+-]?(\d{1,15}\.?\d*|\.\d+)')
_ESCAPES = {b'n': b'\n', b'r': b'\r', b't': b'\t', b'b': b'\b', b'f': b'\f'}


class Reader:
    """Reads one value after another: numbers, names, strings, lists, dictionaries and words."""

    def __init__(self, data, at=0, depth=0):
        self.data, self.at, self.depth = data, at, depth

    def skip(self):
        self.at = _BLANK.match(self.data, self.at).end()

    def value(self):
        self.skip()
        if self.at >= len(self.data):
            raise EOFError
        two, one = self.data[self.at:self.at + 2], self.data[self.at:self.at + 1]
        if two == b'<<' or one == b'[':
            return self._group(b'>>' if two == b'<<' else b']')
        if one == b'(':
            return self._string()
        if one == b'<':
            end = self.data.find(b'>', self.at)
            if end < 0:
                raise EOFError
            if end - self.at > LIMIT_STRING:
                raise Unreadable('This PDF is too large to read.')
            digits = re.sub(rb'[^0-9A-Fa-f]', b'', self.data[self.at + 1:end])
            self.at = end + 1
            return bytes.fromhex((digits + b'0' * (len(digits) % 2)).decode())
        if one == b'/':
            found = _TOKEN.match(self.data, self.at + 1)
            self.at = found.end() if found else self.at + 1
            text = found.group() if found else b''
            return Name(re.sub(rb'#([0-9A-Fa-f]{2})', lambda m: bytes([int(m[1], 16)]), text).decode('latin-1'))
        pointer = _REF.match(self.data, self.at)
        if pointer:
            self.at = pointer.end()
            return Ref((int(pointer[1]),))
        found = _TOKEN.match(self.data, self.at)
        if not found:
            self.at += 1
            return None
        self.at = found.end()
        return float(found.group()) if _NUMBER.fullmatch(found.group()) else Word(found.group())

    def _group(self, end):
        if self.depth > 40:
            raise Unreadable('This PDF could not be read.')
        self.at += len(end)
        self.depth += 1
        items = []
        while True:
            self.skip()
            if self.at >= len(self.data):
                raise EOFError
            if self.data.startswith(end, self.at):
                self.at += len(end)
                break
            if len(items) >= LIMIT_ITEMS:
                raise Unreadable('This PDF is too large to read.')
            items.append(self.value())
        self.depth -= 1
        return items if end == b']' else {key: value for key, value in zip(items[::2], items[1::2]) if isinstance(key, Name)}

    def _string(self):
        out, level = bytearray(), 1
        self.at += 1
        while self.at < len(self.data):
            if len(out) > LIMIT_STRING:
                raise Unreadable('This PDF is too large to read.')
            one = self.data[self.at:self.at + 1]
            self.at += 1
            if one == b'\\':
                octal = _OCTAL.match(self.data, self.at)
                if octal:
                    self.at = octal.end()
                    out.append(int(octal.group(), 8) & 255)
                    continue
                one = self.data[self.at:self.at + 1]
                self.at += 1
                if one not in b'\r\n':
                    out += _ESCAPES.get(one, one)
                continue
            level += (one == b'(') - (one == b')')
            if not level:
                return bytes(out)
            out += one
        raise EOFError


class Pdf:
    def __init__(self, data):
        if b'%PDF-' not in data[:1024]:
            raise Unreadable('This is not a PDF file.')
        self.data, self.objects, self.places = data, {}, {}
        self.until, self.unpacked, self.pieces = time.monotonic() + SECONDS, 0, 0
        # every object says its own number, so the index at the end of the file is not needed. Later copies win.
        for found in re.finditer(rb'(?<![0-9])(\d{1,10})[\0\t\n\f\r ]+\d{1,5}[\0\t\n\f\r ]+obj(?![A-Za-z])', data):
            self.places[int(found[1])] = found.end()
            if len(self.places) > LIMIT_OBJECTS:
                raise Unreadable('This PDF is too large to read.')
        if re.search(rb'/Encrypt[\0\t\n\f\r ]*(\d+[\0\t\n\f\r ]+\d+[\0\t\n\f\r ]+R|<<)', data):
            raise Unreadable('This PDF is protected.')
        for number in list(self.places):
            value = self.get(Ref((number,)))
            if isinstance(value, dict) and value.get('Type') == 'ObjStm':
                self._packed(value)

    def _packed(self, holder):
        body = self.stream(holder)
        try:
            count, first = int(self.get(holder.get('N')) or 0), int(self.get(holder.get('First')) or 0)
            head = Reader(body)
            pairs = [(int(head.value()), int(head.value())) for _ in range(min(count, LIMIT_OBJECTS))]
            for number, offset in pairs:
                if number not in self.places and offset >= 0 and first >= 0 and len(self.objects) < 2 * LIMIT_OBJECTS:
                    self.objects[number] = Reader(body, first + offset).value()
        except (EOFError, TypeError, ValueError):
            return

    def get(self, value):
        for _ in range(20):
            if not isinstance(value, Ref):
                return value
            number = value[0]
            if number not in self.objects:
                self.objects[number] = self._load(number)
            value = self.objects[number]
        return None

    def _load(self, number):
        at = self.places.get(number)
        if at is None:
            return None
        self.check()
        reader = Reader(self.data, at)
        try:
            value = reader.value()
            reader.skip()
        except EOFError:
            return None
        if isinstance(value, dict) and self.data.startswith(b'stream', reader.at):
            start = reader.at + 6
            start += 2 if self.data.startswith(b'\r\n', start) else 1
            value['\0start'] = start
        return value

    def check(self):
        if time.monotonic() > self.until:
            raise Unreadable('This PDF takes too long to read.')

    def stream(self, holder):
        """The unpacked contents, or b'' when it is packed in a way this does not know."""
        start = holder.get('\0start')
        if start is None:
            return b''
        self.check()
        length = self.get(holder.get('Length'))
        end = start + int(length) if isinstance(length, float) and length >= 0 else -1
        if end < 0 or not self.data[end:end + 20].lstrip(_SPACE).startswith(b'endstream'):
            end = self.data.find(b'endstream', start)
        if end < 0:
            return b''
        body = self.data[start:end]
        filters = self.get(holder.get('Filter')) or []
        filters = filters if isinstance(filters, list) else [filters]
        if len(filters) > LIMIT_FILTERS:
            return b''
        for one in filters:
            one = self.get(one)
            try:
                if one in ('FlateDecode', 'Fl'):
                    body = zlib.decompressobj().decompress(body, LIMIT_STREAM)
                elif one in ('ASCII85Decode', 'A85'):
                    body = base64.a85decode(body.strip().removeprefix(b'<~').removesuffix(b'~>'), ignorechars=_SPACE)
                else:
                    return b''
            except (zlib.error, ValueError):
                return b''
        self.unpacked += len(body)
        if self.unpacked > LIMIT_TOTAL:
            raise Unreadable('This PDF is too large to read.')
        return body

    def pages(self):
        """The pages in reading order, each with what it inherits from the ones above it."""
        root = next((v for v in map(self.get, [Ref((n,)) for n in [*self.places, *self.objects]])
                     if isinstance(v, dict) and v.get('Type') == 'Catalog'), None)
        out, seen = [], set()

        def walk(pointer, resources, depth):
            node = self.get(pointer)
            if not isinstance(node, dict) or id(node) in seen or depth > 50:
                return
            seen.add(id(node))
            resources = self.get(node.get('Resources')) or resources
            children = self.get(node.get('Kids'))
            if isinstance(children, list):
                for child in children:
                    walk(child, resources, depth + 1)
            else:
                out.append((node, resources))
        if root:
            walk(root.get('Pages'), {}, 0)
        return out


def _letters(pdf, font):
    """How to turn this font's codes into text."""
    font = pdf.get(font)
    if not isinstance(font, dict):
        return lambda raw: raw.decode('cp1252', 'replace')
    size = 2 if font.get('Subtype') == 'Type0' else 1
    table = pdf.get(font.get('ToUnicode'))
    if not isinstance(table, dict):
        return (lambda raw: '') if size == 2 else (lambda raw: raw.decode('cp1252', 'replace'))
    known, body = {}, pdf.stream(table)
    word = lambda raw: raw.decode('utf-16-be', 'replace')
    for kind, part in re.findall(rb'beginbf(char|range)(.*?)endbf', body, re.S):
        reader, items = Reader(part), []
        try:
            while True:
                items.append(reader.value())
        except EOFError:
            pass
        width = 2 if kind == b'char' else 3
        for row in zip(*[iter(items)] * width):
            if not isinstance(row[0], bytes) or not isinstance(row[-1], (bytes, list)):
                continue
            low = int.from_bytes(row[0], 'big')
            if kind == b'char':
                known[low] = word(row[1]) if isinstance(row[1], bytes) else ''
                continue
            high = int.from_bytes(row[1], 'big') if isinstance(row[1], bytes) else low
            pdf.check()
            for step in range(min(high - low + 1, 65536)):
                if isinstance(row[2], list):
                    known[low + step] = word(row[2][step]) if step < len(row[2]) and isinstance(row[2][step], bytes) else ''
                else:
                    known[low + step] = word((int.from_bytes(row[2], 'big') + step).to_bytes(max(2, len(row[2])), 'big'))
    fallback = (lambda code: '') if size == 2 else (lambda code: bytes([code]).decode('cp1252', 'replace'))
    return lambda raw: ''.join(known.get(code, None) or fallback(code)
                               for code in (int.from_bytes(raw[i:i + size], 'big') for i in range(0, len(raw), size)))


def _times(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _draw(pdf, body, resources, base, out, depth=0):
    """Follow the drawing instructions and note each piece of text with where it lands."""
    resources = resources if isinstance(resources, dict) else {}
    fonts, forms, ready = pdf.get(resources.get('Font')) or {}, pdf.get(resources.get('XObject')) or {}, {}
    now, kept, read = base, [], (lambda raw: '')
    line = text = (1, 0, 0, 1, 0, 0)
    lead, reader, given = 0, Reader(body), []

    def show(parts):
        said = ''
        for part in parts if isinstance(parts, list) else [parts]:
            if isinstance(part, bytes):
                said += read(part)
            elif isinstance(part, float) and part < -180 and said and not said.endswith(' '):
                said += ' '                                    # a wide gap is a space
        spot = _times(text, now)
        out.append((round(spot[5], 1), said))
        pdf.pieces += 1
        if pdf.pieces > LIMIT_PIECES:
            raise Unreadable('This PDF is too large to read.')

    count = 0
    while True:
        try:
            item = reader.value()
        except EOFError:
            return
        count += 1
        if not count % 5000:
            pdf.check()
        if not isinstance(item, Word):
            given.append(item)
            del given[:-8]
            continue
        numbers = [g for g in given if isinstance(g, float)]
        if item == b'q':
            if len(kept) >= LIMIT_KEPT:
                raise Unreadable('This PDF could not be read.')
            kept.append((now, read, lead))
        elif item == b'Q' and kept:
            now, read, lead = kept.pop()
        elif item == b'cm' and len(numbers) >= 6:
            now = _times(tuple(numbers[-6:]), now)
        elif item == b'BT':
            line = text = (1, 0, 0, 1, 0, 0)
        elif item == b'Tf' and given and isinstance(given[0 if len(given) < 2 else -2], Name):
            name = given[0 if len(given) < 2 else -2]
            read = ready.setdefault(name, None) or _letters(pdf, fonts.get(name))
            ready[name] = read
        elif item == b'TL' and numbers:
            lead = numbers[-1]
        elif item == b'Tm' and len(numbers) >= 6:
            line = text = tuple(numbers[-6:])
        elif item in (b'Td', b'TD') and len(numbers) >= 2:
            lead = -numbers[-1] if item == b'TD' else lead
            line = text = _times((1, 0, 0, 1, *numbers[-2:]), line)
        elif item in (b'T*', b"'", b'"'):
            line = text = _times((1, 0, 0, 1, 0, -lead), line)
        if item in (b'Tj', b'TJ', b"'", b'"') and given:
            show(given[-1])
        elif item == b'Do' and given and depth < 5:
            form = pdf.get(forms.get(given[-1])) if isinstance(given[-1], Name) and isinstance(forms, dict) else None
            if isinstance(form, dict) and form.get('Subtype') == 'Form':
                matrix = [pdf.get(n) for n in (pdf.get(form.get('Matrix')) or [])]
                turn = tuple(matrix) if len(matrix) == 6 and all(isinstance(n, float) for n in matrix) else (1, 0, 0, 1, 0, 0)
                _draw(pdf, pdf.stream(form), pdf.get(form.get('Resources')) or resources, _times(turn, now), out, depth + 1)
        elif item == b'ID':                                    # a small picture written into the page: step over it
            end = re.compile(rb'[\0\t\n\f\r ]EI(?=[\0\t\n\f\r ]|$)').search(reader.data, reader.at)
            reader.at = end.end() if end else len(reader.data)
        given = []


def lines(data):
    """Every line of text, page by page, from top to bottom."""
    try:
        pdf, out = Pdf(data), []
        for page, resources in pdf.pages():
            pieces, contents = [], pdf.get(page.get('Contents'))
            holders = [pdf.get(c) for c in (contents if isinstance(contents, list) else [contents])]
            body = b'\n'.join(pdf.stream(h) for h in holders if isinstance(h, dict))
            _draw(pdf, body, resources, (1, 0, 0, 1, 0, 0), pieces)
            by_height = {}
            for height, said in pieces:
                by_height.setdefault(height, []).append(said)
            out += [' '.join(unicodedata.normalize('NFKC', ''.join(by_height[h])).split()) for h in sorted(by_height, reverse=True)]
        return [line for line in out if line]
    except (RecursionError, OverflowError, TypeError, ValueError, IndexError, MemoryError) as problem:
        raise problem if isinstance(problem, Unreadable) else Unreadable('This PDF could not be read.') from None
