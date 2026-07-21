from code_conductor.domain.validation import find_duplicates


def test_find_duplicates_returns_empty_tuple_for_unique_values() -> None:
    assert find_duplicates(("EV-001", "EV-002", "EV-003")) == ()


def test_find_duplicates_returns_sorted_unique_duplicates() -> None:
    values = (
        "EV-003",
        "EV-001",
        "EV-003",
        "EV-002",
        "EV-001",
        "EV-003",
    )

    assert find_duplicates(values) == (
        "EV-001",
        "EV-003",
    )
