"""Запуск из папки `lab2`: python3 main.py."""
from email_finder import find_emails, is_valid_email
from sources import SourceError, read_file, read_url


def show_results(text: str):
    emails = find_emails(text)
    if not emails:
        print('Адреса не найдены.')
        return
    print(f'Найдено уникальных адресов: {len(emails)}')
    for index, email in enumerate(emails, start=1):
        print(f'{index}. {email}')


def run():
    while True:
        try:
            print('\n1 — Проверить email\n2 — Найти email в тексте\n'
                  '3 — Найти email в файле\n4 — Найти email на странице по URL\n0 — Выход')
            command = input('Команда: ').strip()
            if command == '0':
                return
            if command == '1':
                address = input('Email: ')
                print('Корректный email.' if is_valid_email(address) else 'Некорректный email.')
            elif command == '2':
                show_results(input('Текст: '))
            elif command == '3':
                path = input('Путь к TXT/HTML: ')
                encoding = input('Кодировка (Enter — UTF-8): ').strip() or 'utf-8-sig'
                show_results(read_file(path, encoding))
            elif command == '4':
                show_results(read_url(input('URL: ').strip()))
            else:
                raise ValueError('Неизвестная команда')
        except (SourceError, ValueError) as exc:
            print(f'Ошибка: {exc}. Можно повторить операцию.')
        except (EOFError, KeyboardInterrupt):
            print('\nРабота завершена.')
            return


if __name__ == '__main__':
    run()
