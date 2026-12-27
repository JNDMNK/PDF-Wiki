import pytest

from app.processing.metadata import issue_date, title_from_filename


@pytest.mark.parametrize(
    "text, expected",
    [
        ("DEUTSCHE NORM Januar 2020\nDIN 14675-1\nErsatz für\nDIN 14675-1:2018-04", "2020-01"),
        ("Ersatz für DIN 0000 Ausgabe 2012-04\nMärz 2019", "2019-03"),
        ("DIN VDE 0100-410 (VDE 0100-410):2018-10\n2019-05", "2019-05"),
        ("VDE 0100-410\n2018-10\nBeginn der Gültigkeit ist der 1. Mai 2019", "2018-10"),
        ("Siehe DIN 14675-1:2018-04", ""),
    ],
)
def test_issue_date_is_the_one_of_this_edition(text, expected):
    assert issue_date(text) == expected


def test_title_is_the_file_name_without_ending():
    assert title_from_filename("DIN_14675-1  2020.PDF") == "DIN_14675-1  2020"
