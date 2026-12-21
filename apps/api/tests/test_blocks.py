from app.ingest.blocks import paragraphs


def test_paragraphs():
    assert paragraphs("23\nජලය ද්‍රවයකි.\nF = ma\nF = ma") == ["ජලය ද්‍රවයකි.", "F = ma"]
