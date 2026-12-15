from types import SimpleNamespace

from app.exam.chapters import book_grade, match_question


def test_grade_and_verified_matches():
    assert book_grade("Grade 10 Science") == 10
    assert book_grade("11 ශ්‍රේණිය") == 11
    assert book_grade("History 2011") is None
    question = SimpleNamespace(reference_chunk_id=4, topic_id=3, text="unknown")
    assert match_question(question, [], {4: 7}, {3: 5}) == 7
    assert match_question(question, [], {}, {3: 5}) == 5
    assert match_question(question, [], {}, {}) is None
def test_chapter_years():
    import pytest

    from app.schemas.exam import Setup

    params = dict(source="lecture", subject_id=3, chapter_id=7)
    assert Setup(**params, years=[2025,2024,2024]).years == {2024,2025}
    for invalid in [{}, {"years":[]},{"years":[2025],"topic_id":4}]:
        with pytest.raises(ValueError):
            Setup(**params, **invalid)
