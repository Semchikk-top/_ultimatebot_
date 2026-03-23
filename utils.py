import random
import re
import string
from typing import Tuple, Optional, List

import pymorphy3

# Инициализируем анализатор один раз
morph = pymorphy3.MorphAnalyzer()


def normalize_word(word: str) -> str:
    """Приводит слово к нормальной форме (лемме)."""
    if not word:
        return ""
    try:
        parsed = morph.parse(word)[0]
        return parsed.normal_form
    except Exception:
        return word.lower()


def normalize_phrase(phrase: str) -> str:
    """Приводит фразу к нормальной форме (каждое слово лемматизировано)."""
    words = re.findall(r'\b\w+\b', phrase.lower())
    normalized_words = [normalize_word(w) for w in words]
    return " ".join(normalized_words)


def contains_any_word(text: str, word_list: List[str]) -> Tuple[bool, Optional[str]]:
    """
    Проверяет, содержит ли текст хотя бы одно слово/фразу из списка.
    Сравнение происходит по леммам (нормальным формам) слов.
    """
    if not text or not word_list:
        return False, None

    # Лемматизируем весь текст (собираем леммы всех слов)
    words = re.findall(r'\b\w+\b', text.lower())
    lemmatized_words = [normalize_word(w) for w in words]
    normalized_text = " ".join(lemmatized_words)

    for phrase in word_list:
        norm_phrase = normalize_phrase(phrase)
        if norm_phrase in normalized_text:
            # Нашли совпадение – возвращаем исходную фразу для логов
            return True, phrase

    return False, None


def extract_strength_phrase(text: str, trigger: str) -> str:
    """
    Извлекает понятие после триггера силы и приводит его к именительному падежу.
    """
    text = text.lower()
    trigger_lower = trigger.lower()
    # Лемма триггера – не обязательна, но может помочь в паттернах
    trigger_lemma = normalize_phrase(trigger_lower)

    # Паттерны для поиска понятия (оставлены из оригинального кода)
    patterns = [
        rf'{re.escape(trigger_lower)}[а-я]*\s+(?:в|во|на|за|с|у)\s+([а-яё]+(?:\s+[а-яё]+){{0,2}})',
        rf'моя\s+{re.escape(trigger_lower)}\s*[-–—]\s*([а-яё]+(?:\s+[а-яё]+){{0,2}})',
        rf'моя\s+{re.escape(trigger_lower)}\s+([а-яё]+(?:\s+[а-яё]+){{0,2}})',
        rf'{re.escape(trigger_lower)}[а-я]*\s+(?:—\s*это|—|–)\s+([а-яё]+(?:\s+[а-яё]+){{0,2}})',
        rf'([а-яё]+(?:\s+[а-яё]+){{0,2}})$',
    ]

    concept_raw = trigger_lower
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            concept_raw = match.group(1).strip()
            break

    # Удаляем предлоги в начале, если остались
    concept_raw = re.sub(r'^(?:в|во|на|за|с|у|через|без)\s+', '', concept_raw)

    # Разбиваем на слова для лемматизации
    words = re.findall(r'\b\w+\b', concept_raw)
    if not words:
        return trigger_lower.capitalize()

    # Приводим первое слово к именительному падежу
    first_parsed = morph.parse(words[0])[0]
    nominative_first = first_parsed.inflect({'nomn'}) or first_parsed.normal_form

    # Остальные слова просто лемматизируем (они обычно не склоняются)
    other_words = [normalize_word(w) for w in words[1:]]
    concept = " ".join([nominative_first] + other_words)
    return concept.capitalize()


def get_socrates_response(concept: str) -> str:
    """
    Генерирует философский ответ, подставляя понятие в нужных падежах.
    """
    # Извлекаем первое слово понятия для склонения
    words = re.findall(r'\b\w+\b', concept.lower())
    if not words:
        concept_lower = concept
        concept_genitive = concept
    else:
        first_parsed = morph.parse(words[0])[0]
        # Именительный падеж
        concept_nominative = first_parsed.inflect({'nomn'}) or first_parsed.normal_form
        concept_lower = concept_nominative
        if len(words) > 1:
            concept_lower += " " + " ".join([normalize_word(w) for w in words[1:]])

        # Родительный падеж
        concept_genitive = first_parsed.inflect({'gent'}) or first_parsed.normal_form
        if len(words) > 1:
            concept_genitive += " " + " ".join([normalize_word(w) for w in words[1:]])

    # Шаблоны ответов (используем concept_lower для именительного падежа, concept_genitive для родительного)
    templates = [
        f"Ты говоришь, что твоя сила в {concept_lower}. А что такое {concept_lower} для тебя?",
        f"Если {concept_lower} — твоя сила, то что ты без {concept_genitive}?",
        f"Интересно, а может ли {concept_lower} быть слабостью?",
        f"Сократ сказал бы: познай себя. А ты познал свою {concept_lower}?",
        f"А что, если {concept_lower} исчезнет? Останется ли сила?",
        f"Ты считаешь, что сила в {concept_lower}. Но кто определяет, что есть {concept_lower}?",
        f"Представь, что {concept_lower} — это не сила, а слабость. Что тогда?",
        f"Если бы {concept_lower} была твоей силой, как бы ты её использовал?",
    ]
    return random.choice(templates)
