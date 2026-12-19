"""Background workers that expand playlists and download tracks without freezing the UI."""

from __future__ import annotations

import subprocess
import time
from dataclasses import replace
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from hrvatko.binaries import ytdlp_command
from hrvatko.discover import DiscoveredVideo, discover_url
from hrvatko.errors import classify_error, short_status, should_retry
from hrvatko.i18n import t
from hrvatko.models import Track, TrackStatus
from hrvatko.procutil import download_popen_kwargs, kill_process_tree, stall_timeout_seconds, text_kwargs, utf8_env
from hrvatko.youtube_auth import (
    chrome_cookie_problem,
    export_sign_in_cookies,
    launch_sign_in,
    test_sign_in,
    yt_profile_dir,
)
from hrvatko.sizes import apply_actual_size
from hrvatko.ytdlp import (
    FALLBACK_ATTEMPTS,
    DownloadOptions,
    download_command,
    expand_command,
    find_output_file,
    list_media_files,
    looks_like_thumbnail_failure,
    parse_progress_line,
    run_expand,
    load_archive_ids,
    tracks_from_dump_lines,
)


def _popen_kwargs() -> dict:
    kwargs = download_popen_kwargs()
    env = utf8_env()
    kwargs["env"] = env
    return kwargs


class SlotPool:
    """Caps active yt-dlp downloads across every queue tab."""

    def __init__(self, limit: int = 2) -> None:
        self.limit = max(1, min(4, int(limit)))
        self.used = 0

    def set_limit(self, limit: int) -> None:
        self.limit = max(1, min(4, int(limit)))

    def acquire(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True

    def release(self) -> None:
        self.used = max(0, self.used - 1)


class ExpandWorker(QThread):
    log = Signal(str)
    url_tracks = Signal(str, object)
    url_failed = Signal(str, str)
    finished_ok = Signal(int)

    def __init__(
        self,
        urls: list[str],
        ytdlp: str,
        cookies_browser: str,
        cookies_file: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.urls = urls
        self.ytdlp = ytdlp
        self.cookies_browser = cookies_browser
        self.cookies_file = cookies_file
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        added = 0
        for url in self.urls:
            if self._stop:
                break
            self.log.emit(f"Resolving {url}")
            tracks, output, error = self._expand_url(url)
            for line in output.splitlines():
                text = line.strip()
                if text and not text.startswith("{"):
                    self.log.emit(text)
            if not tracks:
                self.url_failed.emit(url, error or "Could not read any tracks from this URL.")
                continue
            self.url_tracks.emit(url, tracks)
            added += len(tracks)
            self.log.emit(f"Queued {len(tracks)} track(s) from {url}")
        self.finished_ok.emit(added)

    def _expand_url(self, url: str) -> tuple[list, str, str]:
        attempts = [None, "youtube:player_client=default,web,android"]
        last_output = ""
        last_error = ""
        for extractor_args in attempts:
            if self._stop:
                break
            command = expand_command(
                self.ytdlp,
                url,
                self.cookies_browser,
                extractor_args,
                self.cookies_file,
            )
            try:
                result = run_expand(command)
            except subprocess.TimeoutExpired:
                last_error = "Timed out while reading the URL."
                self.log.emit(f"ERROR: timed out resolving {url}")
                continue
            except OSError as exc:
                return [], "", str(exc)
            last_output = (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
            tracks = tracks_from_dump_lines(last_output.splitlines(), url)
            if tracks:
                return tracks, last_output, ""
            last_error = _last_error(last_output) or "Could not read any tracks from this URL."
            if classify_error(last_error) in {"private", "unavailable"}:
                break
        return [], last_output, last_error


class DiscoverWorker(QThread):
    log = Signal(str)
    url_videos = Signal(str, object)
    url_failed = Signal(str, str)
    finished_ok = Signal(int)

    def __init__(
        self,
        urls: list[str],
        ytdlp: str,
        cookies_browser: str,
        cookies_file: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.urls = urls
        self.ytdlp = ytdlp
        self.cookies_browser = cookies_browser
        self.cookies_file = cookies_file
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        found = 0
        for url in self.urls:
            if self._stop:
                break
            self.log.emit(f"Searching {url}")
            videos, error = discover_url(url, self.ytdlp, self.cookies_browser, self.cookies_file)
            if not videos:
                self.url_failed.emit(url, error or "No videos were found on this page.")
                continue
            self.url_videos.emit(url, videos)
            found += len(videos)
            self.log.emit(f"Found {len(videos)} video(s) on {url}")
        self.finished_ok.emit(found)


class DownloadWorker(QThread):
    log = Signal(str)
    progress = Signal(str, float, str, str, str)
    status = Signal(str, str, str)
    finished_track = Signal(str, bool, str)

    def __init__(self, track: Track, options: DownloadOptions, parent=None):
        super().__init__(parent)
        self.track = track
        self.options = options
        self._stop = False
        self._proc: subprocess.Popen[str] | None = None

    def stop(self) -> None:
        self._stop = True
        proc = self._proc
        if proc and proc.poll() is None:
            kill_process_tree(proc)

    def run(self) -> None:
        uid = self.track.uid
        last_error = "Download failed."
        hinted_path = ""
        collected: list[str] = []
        self._existing_files = list_media_files(self.options.output_dir)
        self._started_at = time.time()

        for attempt in range(len(FALLBACK_ATTEMPTS)):
            if self._stop:
                self.status.emit(uid, TrackStatus.QUEUED.value, "")
                self.finished_track.emit(uid, False, "Stopped")
                return

            if attempt == 0:
                self.status.emit(uid, TrackStatus.DOWNLOADING.value, "")
            else:
                self.status.emit(uid, TrackStatus.RETRYING.value, last_error)
                self.log.emit(
                    f"Retrying {self.track.title} with fallback {attempt + 1}/{len(FALLBACK_ATTEMPTS)}"
                )

            ok, last_error, hinted_path, collected, stopped = self._run_once(
                attempt, embed_thumbnail=True
            )
            if stopped:
                self.status.emit(uid, TrackStatus.QUEUED.value, "")
                self.finished_track.emit(uid, False, "Stopped")
                return
            if ok:
                note = "Already in archive" if last_error == "skipped" else ""
                self.track.archive_skipped = note == "Already in archive"
                if note != "Already in archive":
                    self.track.force_download = False
                self._record_output(hinted_path)
                self.progress.emit(uid, 100.0, "", "", self.track.quality)
                self.status.emit(uid, TrackStatus.DONE.value, note)
                self.finished_track.emit(uid, True, note)
                return

            if looks_like_thumbnail_failure("\n".join(collected)):
                self.log.emit(
                    f"Thumbnail embedding failed for {self.track.title}; retrying without thumbnail."
                )
                ok, last_error, hinted_path, collected, stopped = self._run_once(
                    attempt, embed_thumbnail=False
                )
                if stopped:
                    self.status.emit(uid, TrackStatus.QUEUED.value, "")
                    self.finished_track.emit(uid, False, "Stopped")
                    return
                if ok:
                    self._record_output(hinted_path)
                    self.progress.emit(uid, 100.0, "", "", self.track.quality)
                    self.status.emit(uid, TrackStatus.DONE.value, "Saved without thumbnail")
                    self.finished_track.emit(uid, True, "Saved without thumbnail")
                    return

            existing = find_output_file(
                self.options.output_dir,
                self.track,
                hinted_path,
                existing=getattr(self, "_existing_files", None),
                started_at=getattr(self, "_started_at", None),
            )
            if existing and looks_like_thumbnail_failure("\n".join(collected)):
                self._record_output(str(existing))
                self.status.emit(uid, TrackStatus.DONE.value, "Saved without thumbnail")
                self.finished_track.emit(uid, True, "Saved without thumbnail")
                return

            if not should_retry(last_error, self.options.signed_in):
                break

        label = short_status(last_error)
        self.track.fail_label = label
        shown = last_error
        if classify_error(last_error) == "auth" and not self.options.signed_in:
            shown = f"{last_error} — {t('signin_hint')}"
        elif chrome_cookie_problem(last_error) and self.options.cookies_browser in {"chrome", "edge"}:
            shown = f"{last_error} — {t('chrome_cookie_hint')}"
        self.status.emit(uid, TrackStatus.FAILED.value, shown)
        self.finished_track.emit(uid, False, shown)

    def _run_once(
        self, attempt: int, embed_thumbnail: bool
    ) -> tuple[bool, str, str, list[str], bool]:
        options = self.options
        if self.track.force_download:
            options = replace(self.options, use_archive=False)
        command = download_command(
            self.track, options, attempt, embed_thumbnail=embed_thumbnail
        )
        self.log.emit("$ " + " ".join(_quote(part) for part in command))
        collected: list[str] = []
        hinted_path = ""
        skipped = False
        try:
            self._proc = subprocess.Popen(command, **_popen_kwargs())
        except OSError as exc:
            return False, str(exc), "", collected, False

        assert self._proc.stdout is not None
        quality = self.track.quality
        stalled = False
        stall_limit = stall_timeout_seconds()
        lines: Queue[str | None] = Queue()
        stdout = self._proc.stdout

        def _reader() -> None:
            try:
                for raw in stdout:
                    lines.put(raw)
            finally:
                lines.put(None)

        reader = Thread(target=_reader, daemon=True)
        reader.start()
        last_activity = time.monotonic()
        try:
            while True:
                if self._stop:
                    self._kill()
                    return False, "Stopped", hinted_path, collected, True
                try:
                    raw = lines.get(timeout=0.2)
                except Empty:
                    if time.monotonic() - last_activity >= stall_limit:
                        stalled = True
                        self.log.emit(
                            f"ERROR: Download stalled after {int(stall_limit)}s with no yt-dlp/ffmpeg output."
                        )
                        self._kill()
                        break
                    continue
                if raw is None:
                    break
                last_activity = time.monotonic()
                line = raw.rstrip("\n")
                if not line:
                    continue
                collected.append(line)
                self.log.emit(line)
                update = parse_progress_line(line)
                if update.quality:
                    quality = update.quality
                    self.track.quality = quality
                if update.converting:
                    self.status.emit(self.track.uid, TrackStatus.CONVERTING.value, "")
                if update.percent is not None:
                    self.progress.emit(
                        self.track.uid,
                        update.percent,
                        update.speed,
                        update.eta,
                        quality,
                    )
                if update.finished_path:
                    hinted_path = update.finished_path
                if update.already_done:
                    skipped = True
                if update.destination:
                    hinted_path = update.destination
        finally:
            rc = self._proc.wait()
            self._proc = None
            reader.join(timeout=1)

        if self._stop:
            return False, "Stopped", hinted_path, collected, True
        if stalled:
            return (
                False,
                f"Download stalled after {int(stall_limit)}s with no yt-dlp/ffmpeg output.",
                hinted_path,
                collected,
                False,
            )
        if skipped:
            return True, "skipped", hinted_path, collected, False
        if rc == 0:
            return True, "", hinted_path, collected, False

        existing = find_output_file(
            self.options.output_dir,
            self.track,
            hinted_path,
            existing=getattr(self, "_existing_files", None),
            started_at=getattr(self, "_started_at", None),
        )
        output = "\n".join(collected)
        if existing and looks_like_thumbnail_failure(output):
            return True, "", str(existing), collected, False
        return False, _last_error(output) or f"yt-dlp exited with code {rc}", hinted_path, collected, False

    def _record_output(self, hinted_path: str) -> None:
        found = find_output_file(
            self.options.output_dir,
            self.track,
            hinted_path,
            existing=getattr(self, "_existing_files", None),
            started_at=getattr(self, "_started_at", None),
        )
        if found:
            apply_actual_size(self.track, found)

    def _kill(self) -> None:
        kill_process_tree(self._proc)


class UpdateWorker(QThread):
    log = Signal(str)
    finished_text = Signal(str, bool)

    def __init__(self, ytdlp: str, parent=None):
        super().__init__(parent)
        self.ytdlp = ytdlp

    def run(self) -> None:
        command = [*ytdlp_command(self.ytdlp), "-U"]
        self.log.emit("$ " + " ".join(command))
        kwargs = text_kwargs()
        kwargs.update({"capture_output": True, "timeout": 120, "stdin": subprocess.DEVNULL})
        try:
            result = subprocess.run(command, **kwargs)
        except subprocess.TimeoutExpired:
            self.finished_text.emit("yt-dlp update timed out.", False)
            return
        except OSError as exc:
            self.finished_text.emit(str(exc), False)
            return
        text = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
        self.log.emit(text or "(no output)")
        self.finished_text.emit(text or "Update finished with no output.", result.returncode == 0)


class ReleaseCheckWorker(QThread):
    finished_check = Signal(object)

    def run(self) -> None:
        from hrvatko.updates import check_for_updates

        self.finished_check.emit(check_for_updates())


class SelfUpdateWorker(QThread):
    progress = Signal(int, str)
    finished_update = Signal(object)

    def __init__(self, release: dict | None = None, parent=None) -> None:
        super().__init__(parent)
        self.release = release or {}

    def run(self) -> None:
        from hrvatko.self_update import SelfUpdateError
        from hrvatko.updater import run_self_update

        def _progress(percent: int, status: str) -> None:
            self.progress.emit(percent, status)

        try:
            plan = run_self_update(self.release, progress=_progress)
            self.finished_update.emit({"ok": True, "plan": plan, "error": "", "key": ""})
        except SelfUpdateError as exc:
            self.finished_update.emit({"ok": False, "plan": {}, "error": str(exc), "key": exc.key})
        except Exception as exc:
            self.finished_update.emit(
                {"ok": False, "plan": {}, "error": str(exc) or "Update failed.", "key": "update_apply_failed"}
            )


class SignInWaitWorker(QThread):
    finished_wait = Signal(bool, str)

    def __init__(self, browser_exe: str, parent=None):
        super().__init__(parent)
        self.browser_exe = browser_exe

    def run(self) -> None:
        try:
            proc = launch_sign_in(self.browser_exe, yt_profile_dir())
        except OSError as exc:
            self.finished_wait.emit(False, str(exc))
            return
        port = int(getattr(proc, "debug_port", 0) or 0)
        exported = False
        last_error = ""
        for _ in range(600):
            if proc.poll() is not None and not exported:
                break
            ok, message = export_sign_in_cookies(port)
            if ok:
                exported = True
                self.finished_wait.emit(True, message)
                proc.wait()
                return
            last_error = message
            self.msleep(1000)
        if exported:
            self.finished_wait.emit(True, "")
            return
        self.finished_wait.emit(False, last_error or "YouTube sign-in cookies were not exported.")


class AuthTestWorker(QThread):
    finished_test = Signal(bool, str)

    def __init__(self, ytdlp: str, config: dict, parent=None):
        super().__init__(parent)
        self.ytdlp = ytdlp
        self.config = dict(config)

    def run(self) -> None:
        ok, message = test_sign_in(ytdlp_command(self.ytdlp), self.config)
        self.finished_test.emit(ok, message)


class DownloadManager(QObject):
    """Schedules DownloadWorker threads with a shared concurrency cap and inter-track delay."""

    log = Signal(str)
    track_progress = Signal(str, float, str, str, str)
    track_status = Signal(str, str, str)
    track_finished = Signal(str, bool, str)
    queue_idle = Signal()
    slot_freed = Signal()

    def __init__(self, pool: SlotPool, parent=None):
        super().__init__(parent)
        self.pool = pool
        self._tracks: dict[str, Track] = {}
        self._pending: list[str] = []
        self._pending_ids: set[str] = set()
        self._archive_ids: set[str] = set()
        self._workers: dict[str, DownloadWorker] = {}
        self._options: DownloadOptions | None = None
        self._delay = 2.5
        self._running = False
        self._paused = False
        self._stopping = False
        self._stopped_by_user = False

    def configure(self, options: DownloadOptions, delay_seconds: float) -> None:
        self._options = options
        self._delay = max(0.0, float(delay_seconds))

    def set_tracks(self, tracks: list[Track]) -> None:
        self._tracks = {track.uid: track for track in tracks}

    def start(self, tracks: list[Track]) -> None:
        self.set_tracks(tracks)
        self._pending = [
            track.uid
            for track in tracks
            if track.status in {TrackStatus.QUEUED, TrackStatus.FAILED}
        ]
        self._pending_ids = set(self._pending)
        self._archive_ids = set()
        if self._options and self._options.use_archive:
            self._archive_ids = load_archive_ids(self._options.output_dir)
        for uid in self._pending:
            track = self._tracks[uid]
            if track.status == TrackStatus.FAILED:
                track.status = TrackStatus.QUEUED
                track.error = ""
                track.fail_label = ""
                track.progress = 0.0
                self.track_status.emit(uid, TrackStatus.QUEUED.value, "")
        self._running = True
        self._paused = False
        self._stopping = False
        self._stopped_by_user = False
        self._pump()

    def pause(self) -> None:
        self._paused = True
        self.log.emit("Paused. Current downloads will finish, then the queue will wait.")

    def resume(self) -> None:
        if not self._running:
            return
        self._paused = False
        self.log.emit("Resumed.")
        self._pump()

    def stop(self) -> None:
        self._stopping = True
        self._stopped_by_user = True
        self._paused = False
        self._pending.clear()
        self._pending_ids.clear()
        for worker in list(self._workers.values()):
            worker.stop()
        self.log.emit("Stopping downloads...")

    def is_running(self) -> bool:
        return self._running

    def is_paused(self) -> bool:
        return self._paused

    def stopped_by_user(self) -> bool:
        return self._stopped_by_user and not self._running

    def cancel_track(self, uid: str) -> None:
        if uid in self._pending_ids or uid in self._pending:
            self._pending_ids.discard(uid)
            if uid in self._pending:
                self._pending.remove(uid)
        self._tracks.pop(uid, None)
        worker = self._workers.get(uid)
        if worker:
            worker.stop()

    def active_count(self) -> int:
        return len(self._workers)

    def pump(self) -> None:
        self._pump()

    def _pump(self) -> None:
        if not self._running or self._paused or self._stopping or not self._options:
            self._maybe_idle()
            return
        while self._pending and not self._paused and not self._stopping:
            if not self.pool.acquire():
                break
            uid = self._pending.pop(0)
            self._pending_ids.discard(uid)
            track = self._tracks.get(uid)
            if not track or track.status == TrackStatus.DONE:
                self.pool.release()
                continue
            worker = DownloadWorker(track, self._options, self)
            worker.log.connect(self.log)
            worker.progress.connect(self.track_progress)
            worker.status.connect(self.track_status)
            worker.finished_track.connect(self._on_worker_finished)
            self._workers[uid] = worker
            worker.start()
        self._maybe_idle()

    def _on_worker_finished(self, uid: str, ok: bool, note: str) -> None:
        worker = self._workers.pop(uid, None)
        if worker:
            worker.wait(1000)
        self.pool.release()
        self.track_finished.emit(uid, ok, note)
        self.slot_freed.emit()
        if self._stopping:
            self._maybe_idle()
            return
        if self._delay > 0 and ok and note != "Already in archive":
            QTimer.singleShot(int(self._delay * 1000), self._pump)
        else:
            self._pump()

    def _maybe_idle(self) -> None:
        if self._workers:
            return
        if self._stopping or (self._running and not self._pending and not self._paused):
            self._running = False
            self._stopping = False
            self.queue_idle.emit()
            self.slot_freed.emit()
        elif self._paused and not self._workers:
            self.log.emit("Queue paused.")


def _last_error(output: str) -> str:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("ERROR:"):
            return line[6:].strip() or line
    return lines[-1] if lines else ""


def _quote(part: str) -> str:
    if " " in part:
        return f'"{part}"'
    return part
