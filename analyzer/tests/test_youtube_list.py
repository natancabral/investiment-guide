import pytest

from analyzer.collector.youtube_list import classify, parse_lines

CID = "UCM3vJxmuJJkk1r0yzFI9eZg"


@pytest.mark.parametrize("line, expected", [
    ("@investidorsardinha", ("handle", "@investidorsardinha")),
    ("https://www.youtube.com/@auvpcapital/videos", ("handle", "@auvpcapital")),
    ("https://www.youtube.com/c/ClubedoValor", ("handle", "c/ClubedoValor")),
    (f"https://www.youtube.com/channel/{CID}", ("channel", CID)),
    (CID, ("channel", CID)),
    ("https://youtu.be/yCo5fySj-48", ("video", "yCo5fySj-48")),
    ("https://www.youtube.com/watch?v=yCo5fySj-48&t=30", ("video", "yCo5fySj-48")),
    ("https://www.youtube.com/shorts/vkYI0r6VN74", ("video", "vkYI0r6VN74")),
    ("https://www.youtube.com/live/vkYI0r6VN74", ("video", "vkYI0r6VN74")),
    ("google.com", None),
    ("investidor sardinha", None),
])
def test_classify(line, expected):
    assert classify(line) == expected


def test_parse_lines_skips_blank_comments_and_repeats():
    assert parse_lines("  a \n\n# comentário\na\nb\n") == ["a", "b"]
