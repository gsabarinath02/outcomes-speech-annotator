from itertools import product

import pytest

from app.services.metrics_service import _edit_distance


def reference_distance(left, right):
    """Full matrix oracle, independent of prefix/suffix trimming and row swapping."""
    matrix = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
    for i in range(len(left) + 1):
        matrix[i][0] = i
    for j in range(len(right) + 1):
        matrix[0][j] = j
    for i in range(1, len(left) + 1):
        for j in range(1, len(right) + 1):
            matrix[i][j] = min(matrix[i - 1][j] + 1, matrix[i][j - 1] + 1,
                               matrix[i - 1][j - 1] + (left[i - 1] != right[j - 1]))
    return matrix[-1][-1]


def test_distance_matches_full_matrix_for_all_short_sequences():
    sequences = ["".join(chars) for length in range(5) for chars in product("ab", repeat=length)]
    for left in sequences:
        for right in sequences:
            expected = reference_distance(left, right)
            assert _edit_distance(left, right) == expected
            assert _edit_distance(list(left), list(right)) == expected


@pytest.mark.parametrize("left,right,expected", [
    ("patient " * 500, "patient " * 500, 0),
    ("context " * 200 + "left" + " end" * 200, "context " * 200 + "right" + " end" * 200, 4),
    ("José", "Jose", 1),
    (["keep"] * 1000 + ["insert"] + ["tail"] * 1000, ["keep"] * 1000 + ["tail"] * 1000, 1),
    (["the", "patient", "is", "well"], ["the", "patient", "is", "not", "well"], 1),
    ("", "anything", 8),
])
def test_distance_preserves_word_and_character_error_counts(left, right, expected):
    assert _edit_distance(left, right) == expected
    assert _edit_distance(right, left) == expected
