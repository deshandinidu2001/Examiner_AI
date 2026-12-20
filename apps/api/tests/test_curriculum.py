from app.ingest.curriculum import EDITIONS, chapter_map, guides


def test_complete_edition_guides():
    expected = {"science10": 20, "science11": 15, "history10": 10,
                "history11": 8, "buddhism10": 23, "buddhism11": 23}
    for digest, (name, size) in EDITIONS.items():
        rows = guides(digest)
        assert len(rows) == len({g.title for g in rows}) == expected.pop(name)
        mapping = chapter_map(digest)
        assert mapping[rows[0].start - 1] is None
        pages = []
        for n, guide in enumerate(rows, 1):
            assert len(guide.choices) == len(set(guide.choices)) == 4
            assert all(guide.choices)
            assert guide.sentence("____").count("____") == 1
            assert "[" not in guide.concept and "]" not in guide.concept
            stop = rows[n].start if n < len(rows) else size + 1
            content = guide.content(stop)
            assert content.reading_pages and content.examples and content.key_theory
            assert set(content.notes) == {"short", "medium", "detailed"}
            assert all(mapping[page] == str(n) for page in content.reading_pages)
            pages.extend(content.reading_pages)
        assert pages == list(range(rows[0].start, size + 1))
    assert not expected
