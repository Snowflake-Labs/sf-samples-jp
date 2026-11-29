"""Display language for messages, chart labels, and diagrams produced by the common modules.

Notebooks call ``set_lang(LANG)`` once in the environment cell. The default is "ja", so code that
never calls ``set_lang`` behaves exactly as before.

    from common import i18n
    i18n.set_lang("en")
    i18n.t("PR 曲線", "PR curve")  # -> "PR curve"

Look up text at call time (inside functions), not at import time, so that ``set_lang`` takes effect.
"""

LANGS = ("ja", "en")
DEFAULT = "ja"

_lang = DEFAULT


def set_lang(lang: str) -> str:
    """Set the display language ("ja" or "en") and return it."""
    global _lang
    if lang not in LANGS:
        raise ValueError(f'LANG must be "ja" or "en" (got {lang!r}) / LANG は "ja" か "en" を指定してください')
    _lang = lang
    return _lang


def get_lang() -> str:
    """Return the current display language."""
    return _lang


def t(ja: str, en: str) -> str:
    """Return the text for the current display language."""
    return en if _lang == "en" else ja


def suffix(lang: str | None = None) -> str:
    """Table-name suffix for language-specific data: "" for ja, "_EN" for en."""
    lang = lang or _lang
    if lang not in LANGS:
        raise ValueError(f'LANG must be "ja" or "en" (got {lang!r})')
    return "_EN" if lang == "en" else ""
