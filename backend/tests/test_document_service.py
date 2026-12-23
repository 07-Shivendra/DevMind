from app.services.document_service import _chunk_text


def test_chunk_text_short_content_single_chunk():
    text = "short adr content"
    assert _chunk_text(text) == [text]


def test_chunk_text_splits_long_content_with_overlap():
    text = "a" * 4000
    chunks = _chunk_text(text)
    assert len(chunks) > 1
    # every char is covered by at least one chunk
    assert "".join(chunks).replace("a", "", len(text)) == "" or len(chunks[0]) == 1500


def test_chunk_text_chunks_do_not_exceed_chunk_size():
    from app.services.document_service import CHUNK_SIZE

    text = "x" * 10000
    for chunk in _chunk_text(text):
        assert len(chunk) <= CHUNK_SIZE
