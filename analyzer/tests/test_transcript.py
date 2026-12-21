from datetime import UTC, datetime, timedelta

from analyzer.collector.youtube_backfill import channel_id, recent_items
from analyzer.media.transcript import clock, paragraphs, to_markdown, to_srt

SEGS = [{"start": 0.0, "dur": 2.5, "text": "Olá, pessoal."}, {"start": 30.2, "dur": 3, "text": "Hoje: Selic."},
        {"start": 61.0, "dur": 4, "text": "Agora  FIIs."}, {"start": 3725.5, "dur": 1, "text": " "}]


def test_paragraphs_group_by_minute():
    ps = paragraphs(SEGS, "")
    assert [p["start"] for p in ps] == [0.0, 61.0]
    assert ps[0]["text"] == "Olá, pessoal. Hoje: Selic."
    assert ps[1]["text"] == "Agora FIIs."


def test_paragraphs_plain_text_without_times():
    ps = paragraphs(None, "Frase um. " * 200)
    assert len(ps) > 1 and all(p["start"] is None for p in ps)


def test_markdown_has_metadata_and_timestamp_links():
    md = to_markdown(title="Vídeo X", url="https://www.youtube.com/watch?v=abc", source="Canal",
                     published_at=datetime(2026, 12, 1, tzinfo=UTC), origin="captions", language="pt",
                     segments=SEGS, text="")
    assert md.startswith("# Vídeo X\n")
    assert "**Publicado:** 01/12/2026" in md and "legenda do YouTube (pt)" in md
    assert "[01:01](https://www.youtube.com/watch?v=abc&t=61s) Agora FIIs." in md


def test_srt_skips_empty_and_formats_times():
    srt = to_srt(SEGS)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,500\nOlá, pessoal.\n")
    assert srt.count("-->") == 3
    assert clock(3725.5) == "1:02:05"


def test_backfill_keeps_recent_long_videos_only():
    now = datetime.now(UTC)
    ts = lambda days: int((now - timedelta(days=days)).timestamp())  # noqa: E731
    entries = [{"id": "a", "title": "Novo", "timestamp": ts(2), "duration": 900},
               {"id": "b", "title": "Curto", "timestamp": ts(3), "duration": 40},
               {"id": "c", "title": "Sem data", "timestamp": None, "duration": 900},
               {"id": "d", "title": "Velho", "timestamp": ts(120), "duration": 900},
               {"id": "e", "title": "Depois do velho", "timestamp": ts(1), "duration": 900}]
    items = recent_items(entries, now - timedelta(days=90), "Canal")
    assert [i.url for i in items] == ["https://www.youtube.com/watch?v=a"]
    assert items[0].video and items[0].author == "Canal"


def test_channel_id_from_feed():
    feed = "https://www.youtube.com/feeds/videos.xml?channel_id=UCM3vJxmuJJkk1r0yzFI9eZg"
    assert channel_id({"feed_url": feed}) == "UCM3vJxmuJJkk1r0yzFI9eZg"
    assert channel_id({"feed_url": None}) is None
