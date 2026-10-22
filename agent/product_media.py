"""Product-ID bound images only; bounded decode, pinned public HTTPS, no redirects."""
from io import BytesIO
import hashlib
import http.client
import ipaddress
import json
from pathlib import Path
import re
import socket
from urllib.parse import urlsplit

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
MEDIA_ROOT = ROOT / 'data/product_media'
CACHE_ROOT = ROOT / 'data/product_media_cache'
MAX_INPUT = 3 * 1024 * 1024
MAX_OUTPUT = 512 * 1024


def normalize_image(raw):
    if len(raw) > MAX_INPUT:
        raise ValueError('Image too large')
    with Image.open(BytesIO(raw)) as image:
        if image.width * image.height > 20_000_000 or image.format not in {'JPEG', 'PNG', 'WEBP'}:
            raise ValueError('Unsupported image')
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1000, 1000))
        background = Image.new('RGB', image.size, 'white')
        if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
            rgba = image.convert('RGBA')
            background.paste(rgba, mask=rgba.getchannel('A'))
        else:
            background.paste(image.convert('RGB'))
        output = BytesIO()
        background.save(output, 'JPEG', quality=80, optimize=True)
        if len(output.getvalue()) > MAX_OUTPUT:
            raise ValueError('Normalized image too large')
        return output.getvalue()


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=3)
        self.address = address

    def connect(self):
        self.sock = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
        except BaseException:
            self.sock.close()
            raise


def fetch_image(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment):
        raise ValueError('Invalid media URL')
    addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise ValueError('Non-public media host')
    connection = PinnedHTTPS(parsed.hostname, sorted(addresses)[0])
    try:
        path = (parsed.path or '/') + ('?' + parsed.query if parsed.query else '')
        connection.request('GET', path, headers={'Accept': 'image/*', 'User-Agent': 'RecommendationDocument/1.0'})
        response = connection.getresponse()
        if response.status != 200 or not response.getheader('Content-Type', '').startswith('image/'):
            raise ValueError('Image unavailable')
        raw = response.read(MAX_INPUT + 1)
        return normalize_image(raw)
    finally:
        connection.close()


def image_for(product_id, media_root=MEDIA_ROOT, cache_root=CACHE_ROOT):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', product_id):
        return None
    try:
        media_root, cache_root = Path(media_root), Path(cache_root)
        index = media_root / 'index.json'
        mapping = json.loads(index.read_text(encoding='utf-8')) if index.exists() else {}
        if not isinstance(mapping, dict):
            return None
        relative = mapping.get(product_id)
        if relative:
            path = (media_root / relative).resolve()
            if not path.is_relative_to(media_root.resolve()) or path.stat().st_size > MAX_INPUT:
                return None
            return normalize_image(path.read_bytes())
        # External URLs are read only from the server-owned, validated real catalog.
        # No external photo may be borrowed for an unrelated simulated ID.
        if not product_id.startswith('REAL_'):
            return None
        from agent.image_catalog import load_real_products
        product = next((p for p in load_real_products() if p['product_id'] == product_id), {})
        url = product.get('image_source_url')
        if not url:
            return None
        key = hashlib.sha256((product_id + ':' + url).encode()).hexdigest()
        cached = cache_root / (key + '.jpg')
        if cached.exists() and cached.stat().st_size <= MAX_INPUT:
            return normalize_image(cached.read_bytes())
        data = fetch_image(url)
        cache_root.mkdir(parents=True, exist_ok=True)
        # Atomic replacement avoids partially written cache files on concurrency.
        import tempfile
        with tempfile.NamedTemporaryFile(dir=cache_root, delete=False, suffix='.tmp') as stream:
            temporary = Path(stream.name)
            stream.write(data)
        try:
            temporary.replace(cached)
        finally:
            temporary.unlink(missing_ok=True)
        return data
    except (OSError, ValueError, TypeError, http.client.HTTPException, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return None
