"""Запуск: python3 -m unittest discover -s tests -v."""
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

import requests

LAB_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB_ROOT))

from email_finder import find_emails, is_valid_email
from sources import MAX_BYTES, SourceError, html_to_text, read_file, read_url
from main import run


class ValidationTests(unittest.TestCase):
    def test_valid_addresses(self):
        for address in ('user@example.org', 'first.last@example.com',
                        'USER@EXAMPLE.COM', 'name+tag@sub.example.org',
                        'user_name-50%@example-domain.com', 'a@b.co',
                        'a@' + 'b' * 63 + '.org', 'a' * 64 + '@example.org'):
            with self.subTest(address=address):
                self.assertTrue(is_valid_email(address))

    def test_invalid_addresses(self):
        addresses = ('', 'plain-text', 'user@', '@example.org', 'user@@example.org',
                     '.user@example.org', 'user.@example.org', 'first..last@example.org',
                     'user@example', 'user@example.c', 'user@-example.org',
                     'user@example-.org', 'user@exam_ple.org', 'user@example..org',
                     'user@example.org.', ' user@example.org', 'user@example.org ',
                     'user@example.org\n', 'us er@example.org', 'user@127.0.0.1',
                     'пользователь@example.org', 'user@пример.рф',
                     '"quoted"@example.org', 'user!tag@example.org',
                     'a' * 65 + '@example.org', 'a@' + 'b' * 64 + '.org')
        for address in addresses:
            with self.subTest(address=address):
                self.assertFalse(is_valid_email(address))

    def test_total_length_boundary(self):
        domain = '.'.join(['b' * 63, 'c' * 63, 'd' * 57, 'org'])
        longest = 'a' * 64 + '@' + domain
        self.assertEqual(len(longest), 254)
        self.assertTrue(is_valid_email(longest))
        self.assertFalse(is_valid_email(longest.replace('d' * 57, 'd' * 58)))


class SearchTests(unittest.TestCase):
    def test_multiple_and_punctuation(self):
        self.assertEqual(find_emails('Анна <anna@example.org>, (help@example.com).'),
                         ['anna@example.org', 'help@example.com'])

    def test_duplicates_and_case(self):
        self.assertEqual(find_emails('a@EXAMPLE.org a@example.org A@example.org'),
                         ['a@EXAMPLE.org', 'A@example.org'])

    def test_rejects_partial_matches(self):
        text = ('bad..name@example.org .name@example.org user@example.org@other.org '
                'user@example.org_bad user@-example.org кириллица@example.org '
                'user@example.orgкириллица user!tag@example.org')
        self.assertEqual(find_emails(text), [])

    def test_empty_and_no_matches(self):
        for text in ('', 'Только обычный текст', 'user@example'):
            self.assertEqual(find_emails(text), [])

    def test_sentence_period_policy(self):
        self.assertFalse(is_valid_email('name@example.org.'))
        self.assertEqual(find_emails('Пишите name@example.org.'), ['name@example.org'])


class FileAndHtmlTests(unittest.TestCase):
    def test_txt_example(self):
        self.assertEqual(find_emails(read_file(LAB_ROOT / 'examples/contacts.txt')),
                         ['anna@example.org', 'support+events@tickets.example.com'])

    def test_html_example(self):
        self.assertEqual(find_emails(read_file(LAB_ROOT / 'examples/page.html')),
                         ['anna@example.org', 'support+events@tickets.example.com',
                          'booking@example.org'])

    def test_html_entities_and_mailto(self):
        page = ('<p>a&#64;example.org</p>'
                '<a href="mailto:help%2Btag@example.org?subject=Hi">Письмо</a>'
                '<style>hidden@example.org</style>')
        self.assertEqual(find_emails(html_to_text(page)),
                         ['a@example.org', 'help+tag@example.org'])

    def test_missing_file_and_directory(self):
        with TemporaryDirectory() as directory:
            for path in (Path(directory) / 'missing.txt', Path(directory)):
                with self.assertRaises(SourceError):
                    read_file(path)

    def test_encoding_bom_and_explicit_encoding(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'data.txt'
            path.write_text('Почта: a@example.org', encoding='utf-8-sig')
            self.assertEqual(find_emails(read_file(path)), ['a@example.org'])
            path.write_text('Почта: a@example.org', encoding='cp1251')
            self.assertEqual(find_emails(read_file(path, 'cp1251')), ['a@example.org'])
            with self.assertRaises(SourceError):
                read_file(path)
            with self.assertRaises(SourceError):
                read_file(path, 'nonexistent-encoding')

    def test_file_size_limit(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'large.txt'
            path.write_bytes(b'x' * (MAX_BYTES + 1))
            with self.assertRaises(SourceError):
                read_file(path)


class UrlTests(unittest.TestCase):
    def response(self, content=b'<p>a@example.org</p>', content_type='text/html; charset=utf-8'):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {'Content-Type': content_type}
        response.encoding = 'utf-8'
        response.iter_content.return_value = iter([content])
        return response

    @patch('sources.requests.get')
    def test_html_response(self, get):
        get.return_value = self.response()
        self.assertEqual(find_emails(read_url('https://example.org/contacts')), ['a@example.org'])
        get.assert_called_once_with('https://example.org/contacts', timeout=10, stream=True)
        get.return_value.raise_for_status.assert_called_once()
        get.return_value.__exit__.assert_called_once()

    @patch('sources.requests.get')
    def test_text_response(self, get):
        get.return_value = self.response(b'Contact: a@example.org', 'text/plain')
        self.assertEqual(find_emails(read_url('https://example.org/contacts')), ['a@example.org'])

    @patch('sources.requests.get')
    def test_invalid_url(self, get):
        for url in ('', 'example.org', 'ftp://example.org', 'file:///tmp/test',
                    'https://', 'http://example.org:bad', 'https://user:pass@example.org',
                    'https://exa mple.org', 'http://[broken'):
            with self.subTest(url=url), self.assertRaises(SourceError):
                read_url(url)
        get.assert_not_called()

    @patch('sources.requests.get')
    def test_network_errors(self, get):
        for error in (requests.Timeout('timeout'), requests.ConnectionError('connection')):
            get.side_effect = error
            with self.assertRaises(SourceError):
                read_url('https://example.org')

    @patch('sources.requests.get')
    def test_http_error(self, get):
        response = self.response()
        response.raise_for_status.side_effect = requests.HTTPError('404')
        get.return_value = response
        with self.assertRaises(SourceError):
            read_url('https://example.org/missing')

    @patch('sources.requests.get')
    def test_nontext_response(self, get):
        get.return_value = self.response(b'PNG', 'image/png')
        with self.assertRaises(SourceError):
            read_url('https://example.org/image')

    @patch('sources.requests.get')
    def test_response_size_limit(self, get):
        response = self.response()
        response.iter_content.return_value = iter([b'x' * MAX_BYTES, b'x'])
        get.return_value = response
        with self.assertRaises(SourceError):
            read_url('https://example.org')

    @patch('sources.requests.get')
    def test_decode_error(self, get):
        get.return_value = self.response(b'\xff', 'text/plain; charset=utf-8')
        with self.assertRaises(SourceError):
            read_url('https://example.org')


class CliTests(unittest.TestCase):
    def test_validation_search_and_bad_command(self):
        answers = ['bad', '1', 'user@example.org', '1', 'bad',
                   '2', 'Почта: a@example.org.', '0']
        with patch('builtins.input', side_effect=answers), patch('sys.stdout', new_callable=io.StringIO) as output:
            run()
        text = output.getvalue()
        self.assertIn('Ошибка:', text)
        self.assertIn('Корректный email.', text)
        self.assertIn('Некорректный email.', text)
        self.assertIn('1. a@example.org', text)

    def test_file_error_does_not_stop_menu(self):
        with patch('main.read_file', side_effect=SourceError('нет файла')):
            with patch('builtins.input', side_effect=['3', 'missing', '', '0']):
                with patch('sys.stdout', new_callable=io.StringIO) as output:
                    run()
        self.assertIn('нет файла', output.getvalue())

    def test_end_of_input(self):
        with patch('builtins.input', side_effect=EOFError):
            with patch('sys.stdout', new_callable=io.StringIO) as output:
                run()
        self.assertIn('Работа завершена', output.getvalue())


if __name__ == '__main__':
    unittest.main()
