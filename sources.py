"""Получение текста из локального файла и страницы HTTP/HTTPS."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests


MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 10


class SourceError(Exception):
    """Ошибка получения или декодирования исходного текста."""


class _PageTextParser(HTMLParser):
    """Берёт текст страницы и адреса mailto; пропускает script и style."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self._ignored += 1
        if self._ignored:
            return
        if tag == 'a':
            for name, value in attrs:
                if name == 'href' and value and value.lower().startswith('mailto:'):
                    # Параметры письма, например subject, не являются адресом.
                    self.parts.append(unquote(urlsplit(value).path))

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self._ignored:
            self._ignored -= 1

    def handle_data(self, data):
        if not self._ignored:
            self.parts.append(data)


def html_to_text(content: str) -> str:
    parser = _PageTextParser()
    parser.feed(content)
    parser.close()
    return '\n'.join(parser.parts)


def read_file(path: str | Path, encoding: str = 'utf-8-sig') -> str:
    """Читает TXT/HTML; UTF-8 BOM разрешён, кодировку можно указать явно."""
    try:
        source = Path(path)
        with source.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise SourceError('Файл превышает ограничение 2 МиБ')
        content = data.decode(encoding)
        return html_to_text(content) if source.suffix.lower() in ('.html', '.htm') else content
    except (OSError, UnicodeError, LookupError, ValueError) as exc:
        raise SourceError(f'Не удалось прочитать файл: {exc}') from exc


def read_url(url: str) -> str:
    """Загружает страницу; таймаут и ограничение размера применяются при чтении."""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or any(character.isspace() for character in url)):
            raise ValueError('Требуется URL HTTP/HTTPS без пробелов и логина/пароля')
        # Проверяет корректность и диапазон порта, если он указан.
        _ = parsed.port
        with requests.get(url, timeout=TIMEOUT, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get('Content-Type', '').lower()
            if content_type and not (
                content_type.startswith('text/')
                or content_type.startswith('application/xhtml+xml')
            ):
                raise SourceError('URL должен возвращать текст или HTML')
            data = bytearray()
            for chunk in response.iter_content(chunk_size=8192):
                data.extend(chunk)
                if len(data) > MAX_BYTES:
                    raise SourceError('Ответ страницы превышает ограничение 2 МиБ')
            encoding = response.encoding if 'charset=' in content_type else 'utf-8-sig'
            content = data.decode(encoding or 'utf-8-sig')
            is_html = 'html' in content_type or (
                not content_type and content.lstrip().lower().startswith(('<!doctype html', '<html'))
            )
            return html_to_text(content) if is_html else content
    except (requests.RequestException, UnicodeError, LookupError, ValueError) as exc:
        raise SourceError(f'Не удалось загрузить страницу: {exc}') from exc
