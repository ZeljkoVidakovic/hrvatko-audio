"""English and Croatian UI strings for Hrvatko MP3 Downloader."""

from __future__ import annotations

from typing import Any

_LANG = "en"

EN: dict[str, str] = {
    "app_subtitle": "Download YouTube songs and playlists in the highest available audio quality.",
    "settings": "Settings",
    "open_settings": "Open Settings",
    "youtube_signed_in": "YouTube: signed in",
    "youtube_signed_out": "YouTube: sign in",
    "youtube_badge_tip": "Open YouTube account settings",
    "paste_urls": "Paste one YouTube song or playlist URL per line",
    "url_placeholder": "https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=...",
    "add_to_queue": "Add to Queue",
    "output_folder": "Output folder",
    "browse": "Browse",
    "format": "Format",
    "format_mp3": "MP3 (320 kbps / best VBR)",
    "format_original": "Original best audio (M4A/Opus)",
    "format_flac": "FLAC",
    "skip_archive": "Skip songs already in downloaded.txt",
    "update_ytdlp": "Update yt-dlp",
    "start": "Start",
    "pause": "Pause",
    "resume": "Resume",
    "stop": "Stop",
    "retry_failed": "Retry Failed",
    "clear_completed": "Clear Completed",
    "open_output": "Open Output Folder",
    "summary": "Done {done} / {total}  ·  Failed {failed}  ·  Active {active}",
    "overall": "Overall  %p%",
    "live_log": "Live yt-dlp log",
    "hide_log": "Hide live log",
    "show_log": "Show live log",
    "singles": "Singles",
    "playlist_fallback": "Playlist",
    "col_num": "#",
    "col_title": "Title / URL",
    "col_quality": "Quality / Format",
    "col_progress": "Progress",
    "col_speed": "Speed / ETA",
    "col_status": "Status",
    "col_error": "Error",
    "status_queued": "Queued",
    "status_downloading": "Downloading",
    "status_retrying": "Retrying (fallback)",
    "status_converting": "Converting",
    "status_done": "Done",
    "status_failed": "Failed",
    "status_private": "Private video",
    "status_unavailable": "Unavailable",
    "need_urls": "Paste one or more http(s) song or playlist URLs, one per line.",
    "reading_urls": "Reading URLs and expanding playlists…",
    "added_tracks": "Added {count} track(s).",
    "queue_finished": "{name} finished.",
    "need_tracks": "Add songs to this tab first.",
    "no_failed": "There are no failed tracks to retry.",
    "stop_before_clear": "Stop or wait for this tab before clearing.",
    "bad_folder": "Cannot use the output folder:\n{error}",
    "choose_folder": "Choose download folder",
    "settings_saved": "Settings saved.",
    "update_title": "Update yt-dlp",
    "update_empty": "No output from yt-dlp -U.",
    "already_running_tab": "This tab is already downloading.",
    "close_downloading_title": "Close playlist tab",
    "close_downloading": "This playlist is still downloading. Stop it and close the tab?",
    "close_cancel": "Would you like to cancel the download?",
    "close_delete_files": "Also delete already downloaded files (entire folder for this tab)",
    "chrome_cookie_hint": "System Chrome or Edge locked or encrypted its cookie database. Use Sign in to YouTube, Firefox, or a cookies.txt file.",
    "signin_exported": "YouTube cookies were saved. You can close the browser window.",
    "signin_hint": "Sign in to YouTube in Settings",
    "missing_bins": "{names} {verb} not available. Install them and add them to PATH, or browse to the .exe files in Settings.",
    "missing_is": "is",
    "missing_are": "are",
    "eta": "ETA {eta}",
    "settings_title": "Settings · Hrvatko MP3 Downloader",
    "tab_general": "General",
    "tab_youtube": "YouTube Account",
    "tab_instructions": "Instructions",
    "settings_intro": "Leave a path empty to search PATH automatically. On Windows, browse to yt-dlp.exe and ffmpeg.exe if they are not on PATH.",
    "concurrent": "Global concurrent downloads",
    "concurrent_tip": "Total yt-dlp downloads across all tabs. 2–3 is the usual safe range.",
    "delay": "Delay between tracks",
    "language": "Language / Jezik",
    "lang_en": "English",
    "lang_hr": "Hrvatski",
    "save": "Save",
    "cancel": "Cancel",
    "browse_ytdlp": "yt-dlp executable",
    "browse_ffmpeg": "ffmpeg executable",
    "yt_intro": "Sign in with Edge or Chrome in a profile used only by this app. Google blocks the built-in Qt browser, so the app opens your installed browser instead.",
    "yt_status_in": "YouTube authentication is configured.",
    "yt_status_out": "Not signed in. Age-restricted videos and some 403 errors need a YouTube sign-in.",
    "sign_in": "Sign in to YouTube",
    "test_signin": "Test Sign-In",
    "sign_out": "Sign Out / Clear Session",
    "cookie_source": "Cookie source",
    "cookie_none": "None",
    "cookie_app": "App YouTube profile",
    "cookie_chrome": "System Chrome",
    "cookie_edge": "System Edge",
    "cookie_firefox": "System Firefox",
    "cookie_file": "cookies.txt file",
    "cookies_file": "cookies.txt",
    "signin_waiting": "Finish signing in, then close the browser window.",
    "signin_no_browser": "Edge or Chrome was not found. Install one of them, or import a cookies.txt file.",
    "signin_done": "Browser closed. Test sign-in to confirm YouTube authentication.",
    "signin_cleared": "YouTube session cleared.",
    "test_ok": "YouTube authentication is working.",
    "test_fail": "YouTube authentication is not working.",
    "test_need_ytdlp": "yt-dlp is required to test sign-in.",
    "instructions_en": "English",
    "instructions_hr": "Hrvatski",
    "instructions_html_en": """
<h2>How to use Hrvatko MP3 Downloader</h2>
<p><b>Playlists and single songs.</b> Paste one URL per line and click Add to Queue. Each playlist URL opens its own tab, named after the playlist and showing the track count, for example <i>BEST of THOMPSON (61)</i>. Single song URLs go to the permanent <b>Singles</b> tab. Start more than one tab at the same time. Settings limits the total number of yt-dlp downloads across all tabs.</p>
<p><b>Tab colors.</b> A pulsing cyan tab is downloading. A red tab was stopped or finished with failed tracks. A green tab finished with every track done and no failures.</p>
<p><b>YouTube sign-in.</b> Open Settings → YouTube Account and click Sign in to YouTube. Edge or Chrome opens a profile used only by this app. Sign in, close that browser window, then click Test Sign-In. This helps with age-restricted videos and bot or 403 blocks. You can also use cookies from system Chrome, Edge, or Firefox, or import a cookies.txt file. Private videos and deleted videos owned by other people cannot be downloaded.</p>
<p><b>Formats and files.</b> MP3 320 / best VBR is the default. Original keeps the best M4A or Opus file. FLAC converts to lossless audio. When skip-archive is on, songs already listed in downloaded.txt in the output folder are skipped. Choose the output folder on the main window. Use Update yt-dlp when YouTube downloads start failing.</p>
""",
    "instructions_html_hr": """
<h2>Kako koristiti Hrvatko MP3 Downloader</h2>
<p><b>Playliste i pojedinačne pjesme.</b> Zalijepite jedan URL po retku i kliknite Dodaj u red. Svaki URL playliste otvara vlastitu karticu, nazvanu po playlisti, s brojem pjesama, na primjer <i>BEST of THOMPSON (61)</i>. Pojedinačni URL-ovi pjesama idu na stalnu karticu <b>Pojedinačno</b>. Možete pokrenuti više kartica odjednom. Postavke ograničavaju ukupan broj yt-dlp preuzimanja na svim karticama.</p>
<p><b>Boje kartica.</b> Pulsirajuća cijan kartica se preuzima. Crvena kartica je zaustavljena ili je završila s neuspjelim pjesmama. Zelena kartica je završila i sve su pjesme preuzete bez grešaka.</p>
<p><b>Prijava na YouTube.</b> Otvorite Postavke → YouTube račun i kliknite Prijava na YouTube. Edge ili Chrome otvara profil koji koristi samo ova aplikacija. Prijavite se, zatvorite taj prozor preglednika, zatim kliknite Provjeri prijavu. To pomaže kod pjesama s dobnim ograničenjem te kod blokada bota ili greške 403. Možete koristiti i kolačiće iz sistemskog Chromea, Edgea ili Firefoxa, ili uvesti datoteku cookies.txt. Privatni i obrisani videozapisi drugih korisnika ne mogu se preuzeti.</p>
<p><b>Formati i datoteke.</b> MP3 320 / najbolji VBR je zadani format. Izvorni zadržava najbolju M4A ili Opus datoteku. FLAC pretvara u audio bez gubitaka. Kad je uključeno preskakanje arhive, pjesme koje su već u downloaded.txt u izlaznoj mapi se preskaču. Izlaznu mapu odaberite na glavnom prozoru. Ažurirajte yt-dlp kad preuzimanja s YouTubea počnu padati.</p>
""",
}

HR: dict[str, str] = {
    "app_subtitle": "Preuzmite YouTube pjesme i playliste u najvišoj dostupnoj audio kvaliteti.",
    "settings": "Postavke",
    "open_settings": "Otvori postavke",
    "youtube_signed_in": "YouTube: prijavljeni",
    "youtube_signed_out": "YouTube: prijava",
    "youtube_badge_tip": "Otvori postavke YouTube računa",
    "paste_urls": "Zalijepite jedan YouTube URL pjesme ili playliste po retku",
    "url_placeholder": "https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=...",
    "add_to_queue": "Dodaj u red",
    "output_folder": "Izlazna mapa",
    "browse": "Pregledaj",
    "format": "Format",
    "format_mp3": "MP3 (320 kbps / najbolji VBR)",
    "format_original": "Izvorni najbolji audio (M4A/Opus)",
    "format_flac": "FLAC",
    "skip_archive": "Preskoči pjesme koje su već u downloaded.txt",
    "update_ytdlp": "Ažuriraj yt-dlp",
    "start": "Pokreni",
    "pause": "Pauza",
    "resume": "Nastavi",
    "stop": "Zaustavi",
    "retry_failed": "Ponovi neuspjele",
    "clear_completed": "Očisti završene",
    "open_output": "Otvori izlaznu mapu",
    "summary": "Gotovo {done} / {total}  ·  Neuspjelo {failed}  ·  Aktivno {active}",
    "overall": "Ukupno  %p%",
    "live_log": "Živi yt-dlp zapis",
    "hide_log": "Sakrij zapis",
    "show_log": "Prikaži zapis",
    "singles": "Pojedinačno",
    "playlist_fallback": "Playlista",
    "col_num": "#",
    "col_title": "Naslov / URL",
    "col_quality": "Kvaliteta / format",
    "col_progress": "Napredak",
    "col_speed": "Brzina / ETA",
    "col_status": "Status",
    "col_error": "Greška",
    "status_queued": "U redu",
    "status_downloading": "Preuzimanje",
    "status_retrying": "Ponavljanje (rezerva)",
    "status_converting": "Pretvaranje",
    "status_done": "Gotovo",
    "status_failed": "Neuspjelo",
    "status_private": "Privatni video",
    "status_unavailable": "Nedostupno",
    "need_urls": "Zalijepite jedan ili više http(s) URL-ova pjesama ili playlisti, jedan po retku.",
    "reading_urls": "Čitanje URL-ova i širenje playlisti…",
    "added_tracks": "Dodano pjesama: {count}.",
    "queue_finished": "{name} je završio.",
    "need_tracks": "Prvo dodajte pjesme na ovu karticu.",
    "no_failed": "Nema neuspjelih pjesama za ponavljanje.",
    "stop_before_clear": "Zaustavite ili pričekajte ovu karticu prije čišćenja.",
    "bad_folder": "Izlazna mapa se ne može koristiti:\n{error}",
    "choose_folder": "Odaberite mapu za preuzimanje",
    "settings_saved": "Postavke su spremljene.",
    "update_title": "Ažuriraj yt-dlp",
    "update_empty": "Nema izlaza iz yt-dlp -U.",
    "already_running_tab": "Ova kartica se već preuzima.",
    "close_downloading_title": "Zatvori karticu playliste",
    "close_downloading": "Ova playlista se još preuzima. Zaustaviti je i zatvoriti karticu?",
    "close_cancel": "Želite li otkazati preuzimanje?",
    "close_delete_files": "Također obriši već preuzete datoteke (cijelu mapu ove kartice)",
    "chrome_cookie_hint": "Sistemski Chrome ili Edge zaključao je ili šifrirao bazu kolačića. Koristite Prijavu na YouTube, Firefox ili datoteku cookies.txt.",
    "signin_exported": "YouTube kolačići su spremljeni. Možete zatvoriti prozor preglednika.",
    "signin_hint": "Prijavite se na YouTube u Postavkama",
    "missing_bins": "Nije moguće pronaći: {names}. Instalirajte ih i dodajte na PATH ili odaberite .exe datoteke u Postavkama.",
    "missing_is": "",
    "missing_are": "",
    "eta": "ETA {eta}",
    "settings_title": "Postavke · Hrvatko MP3 Downloader",
    "tab_general": "Općenito",
    "tab_youtube": "YouTube račun",
    "tab_instructions": "Upute",
    "settings_intro": "Ostavite putanju praznom za automatsku pretragu PATH-a. Na Windowsima odaberite yt-dlp.exe i ffmpeg.exe ako nisu na PATH-u.",
    "concurrent": "Ukupna istodobna preuzimanja",
    "concurrent_tip": "Ukupan broj yt-dlp preuzimanja na svim karticama. 2–3 je uobičajeni siguran raspon.",
    "delay": "Pauza između pjesama",
    "language": "Language / Jezik",
    "lang_en": "English",
    "lang_hr": "Hrvatski",
    "save": "Spremi",
    "cancel": "Odustani",
    "browse_ytdlp": "yt-dlp program",
    "browse_ffmpeg": "ffmpeg program",
    "yt_intro": "Prijavite se putem Edgea ili Chromea u profilu koji koristi samo ova aplikacija. Google blokira ugrađeni Qt preglednik, pa aplikacija otvara instalirani preglednik.",
    "yt_status_in": "YouTube prijava je postavljena.",
    "yt_status_out": "Niste prijavljeni. Pjesme s dobnim ograničenjem i neke greške 403 trebaju prijavu na YouTube.",
    "sign_in": "Prijava na YouTube",
    "test_signin": "Provjeri prijavu",
    "sign_out": "Odjava / očisti sesiju",
    "cookie_source": "Izvor kolačića",
    "cookie_none": "Nema",
    "cookie_app": "YouTube profil aplikacije",
    "cookie_chrome": "Sistemski Chrome",
    "cookie_edge": "Sistemski Edge",
    "cookie_firefox": "Sistemski Firefox",
    "cookie_file": "Datoteka cookies.txt",
    "cookies_file": "cookies.txt",
    "signin_waiting": "Dovršite prijavu, zatim zatvorite prozor preglednika.",
    "signin_no_browser": "Edge ili Chrome nije pronađen. Instalirajte jedan od njih ili uvezite datoteku cookies.txt.",
    "signin_done": "Preglednik je zatvoren. Provjerite prijavu da potvrdite YouTube autentifikaciju.",
    "signin_cleared": "YouTube sesija je očišćena.",
    "test_ok": "YouTube autentifikacija radi.",
    "test_fail": "YouTube autentifikacija ne radi.",
    "test_need_ytdlp": "Za provjeru prijave potreban je yt-dlp.",
    "instructions_en": "English",
    "instructions_hr": "Hrvatski",
    "instructions_html_en": EN["instructions_html_en"],
    "instructions_html_hr": EN["instructions_html_hr"],
}

TABLES = {"en": EN, "hr": HR}

STATUS_KEYS = {
    "Queued": "status_queued",
    "Downloading": "status_downloading",
    "Retrying (fallback)": "status_retrying",
    "Converting": "status_converting",
    "Done": "status_done",
    "Failed": "status_failed",
    "Private video": "status_private",
    "Unavailable": "status_unavailable",
}


def set_language(code: str) -> None:
    global _LANG
    _LANG = code if code in TABLES else "en"


def language() -> str:
    return _LANG


def t(key: str, **kwargs: Any) -> str:
    table = TABLES.get(_LANG, EN)
    text = table.get(key) or EN.get(key) or key
    if kwargs:
        return text.format(**kwargs)
    return text


def status_text(status: str) -> str:
    key = STATUS_KEYS.get(status)
    return t(key) if key else status


def keys_match() -> bool:
    return set(EN) == set(HR)
