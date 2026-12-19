import unittest
from pathlib import Path

from hrvatko.models import Track
from hrvatko.ytdlp import (
    DownloadOptions,
    download_command,
    output_template,
    parse_progress_line,
    parse_urls,
    sanitize_folder_name,
    tracks_from_dump_lines,
)


class ParseTests(unittest.TestCase):
    def test_parse_urls_skips_blank_and_comments(self):
        text = """
        # playlist
        https://www.youtube.com/watch?v=aaa
        not a url
        https://www.youtube.com/playlist?list=bbb
        https://www.youtube.com/watch?v=aaa
        """
        self.assertEqual(
            parse_urls(text),
            [
                "https://www.youtube.com/watch?v=aaa",
                "https://www.youtube.com/playlist?list=bbb",
            ],
        )

    def test_progress_line(self):
        update = parse_progress_line(
            "[download]  45.2% of    3.45MiB at    1.23MiB/s ETA 00:02"
        )
        self.assertEqual(update.percent, 45.2)
        self.assertIn("MiB/s", update.speed)
        self.assertEqual(update.eta, "00:02")

    def test_already_downloaded(self):
        update = parse_progress_line("[download] Song has already been downloaded")
        self.assertTrue(update.already_done)
        self.assertEqual(update.percent, 100.0)

    def test_playlist_expansion(self):
        lines = [
            '{"id":"aaa","title":"First","url":"https://www.youtube.com/watch?v=aaa","playlist_title":"Mix","playlist_index":1}',
            '{"id":"bbb","title":"Second","url":"https://www.youtube.com/watch?v=bbb","playlist_title":"Mix","playlist_index":2}',
        ]
        tracks = tracks_from_dump_lines(lines, "https://www.youtube.com/playlist?list=xyz")
        self.assertEqual(len(tracks), 2)
        self.assertEqual(tracks[0].playlist_title, "Mix")
        self.assertEqual(tracks[1].playlist_index, 2)
        self.assertEqual(output_template(tracks[0]), "Mix/001 - %(title)s.%(ext)s")

    def test_single_song_template(self):
        track = Track(title="Solo", url="https://youtu.be/aaa")
        self.assertEqual(output_template(track), "%(title)s.%(ext)s")

    def test_sanitize_folder(self):
        self.assertEqual(sanitize_folder_name('Best: Hits?'), "Best_ Hits_")

    def test_fallback_command_uses_player_clients(self):
        track = Track(title="Song", url="https://www.youtube.com/watch?v=aaa")
        options = DownloadOptions(
            ytdlp="yt-dlp",
            ffmpeg="/usr/bin/ffmpeg",
            output_dir=Path("/tmp/out"),
            audio_format="mp3",
        )
        first = download_command(track, options, 0)
        second = download_command(track, options, 1)
        self.assertIn("bestaudio/best", first)
        self.assertNotIn("--extractor-args", first)
        self.assertIn("bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best", second)
        self.assertIn("youtube:player_client=default,web,android", second)
        self.assertIn("--audio-quality", first)
        self.assertIn("0", first)


if __name__ == "__main__":
    unittest.main()
