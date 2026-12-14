from app.ingest.mcq_topics import Page, PageAssignments, assignments_for


def test_page_assignments_require_printed_numbers_and_known_subject_topics() -> None:
    class Model:
        def request(self, system, text, schema, *, max_output, jpeg):
            assert schema is PageAssignments
            assert jpeg == b"original-image"
            return schema.model_validate({"questions": [
                {"number": 9, "topic": "sources"},
                {"number": 10, "topic": "electricity"},
                {"number": 11, "topic": "settlement"},
                {"number": 11, "topic": "culture"},
                {"number": 12, "topic": None},
                {"number": 99, "topic": "sources"},
            ]})

    page = Page(1, "history", "Original.pdf", "a" * 64, 2025, 2, {9: 7, 10: 8, 11: 9, 12: 10})
    assert assignments_for(Model(), page, b"original-image") == {9: "sources"}
