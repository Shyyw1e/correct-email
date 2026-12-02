"""Проверка email и поиск по явно заданному учебному подмножеству синтаксиса."""
import re


# Локальная часть: буквы ASCII, цифры, _, %, +, -; точки только между частями.
LOCAL_PART = r'[A-Za-z0-9_%+-]+(?:\.[A-Za-z0-9_%+-]+)*'
# Метка домена: 1–63 символа, дефис только внутри.
DOMAIN_LABEL = r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?'
EMAIL_PATTERN = (
    rf'(?=.{{1,254}}\Z)(?=[^@]{{1,64}}@)'
    rf'{LOCAL_PART}@(?:{DOMAIN_LABEL}\.)+[A-Za-z]{{2,63}}'
)
EMAIL_RE = re.compile(EMAIL_PATTERN, re.ASCII)

# Более широкие кандидаты: нельзя вырезать good@example.org из
# bad..good@example.org, good@example.org@other.org или кириллического адреса.
# Здесь \w намеренно учитывает Unicode, чтобы такой токен отвергался целиком.
CANDIDATE_RE = re.compile(r"[\w.!#$%&'*+/=?^`{|}~@-]+")


def is_valid_email(value: str) -> bool:
    """Проверяет всю строку без обрезки пробелов и без проверки доставки почты."""
    return EMAIL_RE.fullmatch(value) is not None


def find_emails(text: str) -> list[str]:
    """Ищет уникальные адреса в порядке появления, сохраняя регистр.

    В поисковом режиме конечные точки считаются пунктуацией предложения.
    Это отдельное правило извлечения: полная проверка адреса с точкой в конце
    всегда возвращает False.
    """
    result = []
    seen = set()
    for match in CANDIDATE_RE.finditer(text):
        candidate = match.group().rstrip('.')
        if '@' not in candidate or not is_valid_email(candidate):
            continue
        # Домен нечувствителен к регистру. Локальную часть не нормализуем.
        local, domain = candidate.rsplit('@', 1)
        key = (local, domain.lower())
        if key not in seen:
            seen.add(key)
            result.append(candidate)
    return result
