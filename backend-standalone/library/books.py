"""Read text and reflowable EPUB in spine order, and export a selected path."""
import io
import posixpath
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, BadZipFile

MAX_BYTES = 16 * 1024 * 1024
MAX_EXPANDED = 48 * 1024 * 1024


def paragraphs(text):
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        value = block.strip()
        # Keep single-paragraph books usable without losing characters.
        for start in range(0, len(value), 4000):
            yield value[start:start + 4000]


def xml(data):
    if re.search(br"<!\s*(?:ENTITY|DOCTYPE\s+[^>]*\[)", data.replace(b"\0", b""), re.I):
        raise ValueError("This EPUB contains unsupported XML declarations.")
    return ET.fromstring(data)


def epub_sections(path):
    with ZipFile(path) as archive:
        files = archive.infolist()
        if len(files) > 4096 or sum(item.file_size for item in files) > MAX_EXPANDED:
            raise ValueError("Expanded EPUB exceeds the library limit.")
        if "META-INF/encryption.xml" in archive.namelist():
            raise ValueError("Encrypted EPUB resources are unsupported.")
        container = xml(archive.read("META-INF/container.xml"))
        package = container.find(".//{*}rootfile").attrib["full-path"]
        book = xml(archive.read(package))
        if any(e.text == "pre-paginated" for e in book.findall(".//{*}meta")):
            raise ValueError("Choose a reflowable EPUB.")
        manifest = {e.attrib["id"]: e.attrib["href"] for e in book.findall(".//{*}manifest/{*}item")}
        for number, ref in enumerate(book.findall(".//{*}spine/{*}itemref"), 1):
            href = unquote(manifest[ref.attrib["idref"]].split("#")[0])
            doc = xml(archive.read(posixpath.normpath(posixpath.join(posixpath.dirname(package), href))))
            body = doc.find(".//{*}body")
            if body is None:
                continue
            blocks, buffer = [], []
            def flush():
                value = " ".join("".join(buffer).split())
                blocks.extend(paragraphs(value))
                buffer.clear()
            def visit(el):
                tag = el.tag.split("}")[-1]
                if tag in ("script", "style"):
                    return
                boundary = tag in ("p", "div", "section", "li", "blockquote", "br", "h1", "h2", "h3", "tr")
                if boundary:
                    flush()
                buffer.append(el.text or "")
                for child in el:
                    visit(child)
                    buffer.append(child.tail or "")
                if boundary:
                    flush()
            visit(body)
            flush()
            heading = next((e for e in body.iter() if e.tag.split("}")[-1] in ("h1", "h2")), None)
            label = "".join(heading.itertext()).strip() if heading is not None else f"Section {number}"
            for value in blocks:
                yield label[:160], value


def parse(path: Path, kind):
    if kind == ".epub":
        try:
            yield from epub_sections(path)
        except (BadZipFile, KeyError, AttributeError, ET.ParseError, RecursionError, RuntimeError) as exc:
            raise ValueError("The EPUB package or its reading order is invalid.") from exc
        return
    data = path.read_bytes()
    try:
        text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Save this text as UTF-8 or UTF-16 and import again.") from exc
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        raise ValueError("This file contains binary data.")
    chapter = "Opening"
    for value in paragraphs(text):
        first = value.splitlines()[0]
        if re.match(r"^(chapter|part|book)\s+\S", first, re.I) and len(first) <= 120:
            chapter = first
        yield chapter, value


def export_epub(identifier, title, author, rows):
    output = io.BytesIO()
    with ZipFile(output, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        z.writestr("book.opf", f'''<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">{escape(identifier)}</dc:identifier><dc:title>{escape(title)}</dc:title><dc:creator>{escape(author)}</dc:creator><dc:language>und</dc:language><meta property="dcterms:modified">{stamp}</meta></metadata><manifest><item id="text" href="story.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="text"/></spine></package>''')
        header = '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>' + escape(title) + '</title></head><body>'
        z.writestr("nav.xhtml", header + '<nav epub:type="toc"><h1>Contents</h1><ol><li><a href="story.xhtml">' + escape(title) + '</a></li></ol></nav></body></html>')
        z.writestr("story.xhtml", header + ''.join('<p>' + escape(r["text"]) + '</p>' for r in rows) + '</body></html>', compress_type=ZIP_DEFLATED)
    return output.getvalue()
