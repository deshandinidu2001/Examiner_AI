from app.exam.science_essay import numbered_parts
from app.grading.booklet import omit_blank_spaces


def test_labels_follow_sections_roman_numbers_and_table_subparts():
    assert numbered_parts(8, [
        "8.  (<i>A</i>) (i)   Main prompt",
        "(ii)   Second prompt",
        "(a)", "(b)",
        "(<i>B</i>) (i)   New section",
        "(<i>C</i>)   Standalone prompt",
    ]) == ["8. (A) (i)", "8. (A) (ii) (a)", "8. (A) (ii) (b)", "8. (B) (i)", "8. (C)"]


def test_blank_numbered_spaces_are_not_attempted_answers():
    answer = "1. (A) (i)\n\n1. (A) (ii) (a)\nනයිට්‍රජන්\n\n5. (A) (i)\n\n"
    assert omit_blank_spaces(answer) == "1. (A) (ii) (a)\nනයිට්‍රජන්"
    assert omit_blank_spaces("1. (A) (i)\n\n5. (A) (i)\n") == ""
    assert omit_blank_spaces("7. Existing free-form answer") == "7. Existing free-form answer"
