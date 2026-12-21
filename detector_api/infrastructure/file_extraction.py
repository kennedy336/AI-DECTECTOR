"""Extraction du texte des fichiers envoyés à l'API.

Chaque format a son extracteur ; ``FileTextExtractor`` choisit le bon selon
l'extension. Pour ajouter un format, on écrit un extracteur et on l'ajoute à
``default_text_extractor()``, sans modifier le reste.
"""
from __future__ import annotations

import io
import re
from html.parser import HTMLParser
from pathlib import PurePath
from typing import Callable, Mapping

from detector_api.domain.errors import InvalidFileError, UnsupportedFileTypeError

FormatExtractor = Callable[[bytes], str]


class FileTextExtractor:
    """Implémente ``TextExtractor`` en déléguant à un extracteur par extension."""

    def __init__(self, extractors: Mapping[str, FormatExtractor]) -> None:
        self._extractors = {ext.lower(): extractor for ext, extractor in extractors.items()}

    @property
    def supported_extensions(self) -> tuple[str, ...]:
        return tuple(sorted(self._extractors))

    def extract(self, filename: str, content: bytes) -> str:
        extension = PurePath(filename or "").suffix.lower()
        extractor = self._extractors.get(extension)
        if extractor is None:
            raise UnsupportedFileTypeError(
                f"Format « {extension or 'sans extension'} » non pris en charge. "
                f"Formats acceptés : {', '.join(self.supported_extensions)}"
            )
        if not content:
            raise InvalidFileError(f"Le fichier « {filename} » est vide")
        try:
            text = extractor(content)
        except (UnsupportedFileTypeError, InvalidFileError):
            raise
        except Exception as exc:  # noqa: BLE001 - toute erreur de lecture devient une erreur claire
            raise InvalidFileError(f"Impossible de lire « {filename} » : {exc}") from exc

        text = _normalize_whitespace(text)
        if not text:
            hint = " (PDF scanné ? Le texte d'une image n'est pas lu.)" if extension == ".pdf" else ""
            raise InvalidFileError(f"Aucun texte trouvé dans « {filename} »{hint}")
        return text


def default_text_extractor() -> FileTextExtractor:
    return FileTextExtractor(
        {
            ".txt": decode_text,
            ".md": decode_text,
            ".html": extract_html,
            ".htm": extract_html,
            ".docx": extract_docx,
            ".pdf": extract_pdf,
        }
    )


# --- Extracteurs par format ---------------------------------------------------


def decode_text(content: bytes) -> str:
    """UTF-8 (avec ou sans BOM), UTF-16 avec BOM, sinon Windows-1252."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def extract_html(content: bytes) -> str:
    parser = _VisibleTextParser()
    parser.feed(decode_text(content))
    parser.close()
    return parser.text()


def extract_docx(content: bytes) -> str:
    from docx import Document  # import local : dépendance chargée seulement si besoin

    document = Document(io.BytesIO(content))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            paragraphs.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(paragraphs)


def extract_pdf(content: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise InvalidFileError("Le PDF est protégé par un mot de passe")
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except PdfReadError as exc:
        raise InvalidFileError(f"PDF illisible : {exc}") from exc


# --- Outils internes ----------------------------------------------------------


class _VisibleTextParser(HTMLParser):
    _SKIPPED = {"script", "style", "noscript", "template", "head"}
    _BLOCKS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIPPED:
            self._skip_depth += 1
        elif tag in self._BLOCKS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIPPED and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self._BLOCKS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def _normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[^\S\n]+", " ", text)  # tout blanc sauf le saut de ligne (dont l'espace insécable)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
