"""The source reader finds image pages inside a PDF with text, and quotes survive OCR."""

from scripts.source_text import quote_found, textless_pages


def test_image_pages_are_found_only_in_a_document_that_is_partly_images() -> None:
    page = "x" * 100 + "\f"
    # Three image pages of seven: at least three, and over a fifth of the document.
    assert textless_pages(page * 4 + "\f\f\f") == [5, 6, 7]
    # A cover or a figure page costs no OCR.
    assert textless_pages(page + "\f" + page) == []
    # Three image pages in a long document are under a fifth of it.
    assert textless_pages(page * 40 + "\f\f\f") == []


def test_a_quote_matches_the_reading_that_ocr_gives_to_ai() -> None:
    page = "After Al was added, student idea submissions rose by 60%, with more."
    assert quote_found("After AI was added, student idea submissions rose by 60%", page)
    assert quote_found(
        "GenAI tools help teachers plan lessons",
        "the GenAl tools help teachers plan lessons each day",
    )
    assert quote_found(
        "SocraticAI integrates diagnostic engines",
        "SocraticAl integrates diagnostic engines that classify errors",
    )


def test_the_ocr_reading_does_not_loosen_other_words() -> None:
    assert not quote_found(
        "After AI was added, submissions fell by 60%",
        "After Al was added, student idea submissions rose by 60%",
    )
    assert not quote_found(
        "the system did not fail in any trial run",
        "the system did not fall in any trial run at all",
    )
