"""Lecture des fichiers envoyés : contrôle de taille, puis extraction du texte."""
from __future__ import annotations

import re
from dataclasses import dataclass

from detector_api.domain.errors import FileTooLargeError
from detector_api.domain.ports import TextExtractor


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    text: str

    @property
    def characters(self) -> int:
        return len(self.text)

    @property
    def words(self) -> int:
        return len(re.findall(r"\w+", self.text))

    def summary(self) -> dict[str, object]:
        return {"filename": self.filename, "characters": self.characters, "words": self.words}


class DocumentReader:
    """Transforme un fichier reçu en texte analysable."""

    def __init__(self, extractor: TextExtractor, max_bytes: int) -> None:
        self._extractor = extractor
        self.max_bytes = max_bytes

    @property
    def supported_extensions(self) -> tuple[str, ...]:
        return self._extractor.supported_extensions

    def read(self, filename: str, content: bytes) -> ExtractedDocument:
        if len(content) > self.max_bytes:
            raise FileTooLargeError(
                f"Le fichier dépasse la taille maximale de {self.max_bytes // (1024 * 1024)} Mo"
            )
        return ExtractedDocument(filename=filename, text=self._extractor.extract(filename, content))
