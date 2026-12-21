"""Tests de l'extraction du texte des fichiers."""
from __future__ import annotations

import pytest

from detector_api.application.documents import DocumentReader
from detector_api.domain.errors import FileTooLargeError, InvalidFileError, UnsupportedFileTypeError
from detector_api.infrastructure.file_extraction import default_text_extractor
from tests.documents import make_docx, make_pdf

extractor = default_text_extractor()


def test_supported_extensions():
    assert extractor.supported_extensions == (".docx", ".htm", ".html", ".md", ".pdf", ".txt")


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Texte accentué : élève.".encode("utf-8"), "Texte accentué : élève."),
        ("\ufeffAvec BOM".encode("utf-8"), "Avec BOM"),
        ("Ancien encodage : été".encode("cp1252"), "Ancien encodage : été"),
        ("UTF-16 : à".encode("utf-16"), "UTF-16 : à"),
    ],
)
def test_text_encodings(content, expected):
    assert extractor.extract("essai.txt", content) == expected


def test_markdown_is_read_as_text_and_extension_case_is_ignored():
    assert extractor.extract("NOTES.MD", b"# Titre\n\nParagraphe") == "# Titre\n\nParagraphe"


def test_html_keeps_visible_text_only():
    html = b"""<html><head><title>T</title><style>p{}</style></head>
    <body><h1>Titre</h1><script>alert(1)</script><p>Premier&nbsp;paragraphe.</p><p>Second.</p></body></html>"""

    assert extractor.extract("page.html", html) == "Titre\n\nPremier paragraphe.\n\nSecond."


def test_docx_paragraphs():
    content = make_docx("Premier paragraphe du devoir.", "Deuxième paragraphe.")

    assert extractor.extract("devoir.docx", content) == "Premier paragraphe du devoir.\nDeuxième paragraphe."


def test_pdf_text():
    assert extractor.extract("rapport.pdf", make_pdf("Hello from a PDF file")) == "Hello from a PDF file"


def test_unsupported_extension():
    with pytest.raises(UnsupportedFileTypeError, match=r"\.exe"):
        extractor.extract("programme.exe", b"MZ")


def test_empty_file():
    with pytest.raises(InvalidFileError, match="vide"):
        extractor.extract("vide.txt", b"")


def test_whitespace_only_file_has_no_text():
    with pytest.raises(InvalidFileError, match="Aucun texte"):
        extractor.extract("espaces.txt", b"   \n\t  ")


def test_corrupted_docx_and_pdf():
    with pytest.raises(InvalidFileError):
        extractor.extract("faux.docx", b"ceci n'est pas un docx")
    with pytest.raises(InvalidFileError):
        extractor.extract("faux.pdf", b"ceci n'est pas un pdf")


def test_reader_enforces_size_limit():
    reader = DocumentReader(extractor, max_bytes=10)

    with pytest.raises(FileTooLargeError):
        reader.read("long.txt", b"x" * 11)
    document = reader.read("court.txt", b"deux mots")
    assert document.summary() == {"filename": "court.txt", "characters": 9, "words": 2}
