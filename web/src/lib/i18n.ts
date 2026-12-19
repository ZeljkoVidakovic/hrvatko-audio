export type Lang = "en" | "hr";

const EN: Record<string, string> = {
  subtitle: "Download YouTube songs and playlists in the highest available audio quality.",
  settings: "Settings",
  youtube_in: "YouTube: signed in",
  youtube_out: "YouTube: sign in",
  paste: "Paste one YouTube song or playlist URL per line",
  add: "Add to Queue",
  format: "Format",
  format_mp3: "MP3 (320 kbps / best VBR)",
  format_original: "Original best audio (M4A/Opus)",
  format_flac: "FLAC",
  archive: "Skip songs already in downloaded.txt",
  update: "Update yt-dlp",
  start: "Start",
  pause: "Pause",
  resume: "Resume",
  stop: "Stop",
  retry: "Retry Failed",
  clear: "Clear Completed",
  singles: "Singles",
  language: "Language / Jezik",
  instructions: "Instructions",
  youtube: "YouTube Account",
  general: "General",
  upload: "Upload cookies.txt",
  test: "Test Sign-In",
  clear_session: "Sign Out / Clear Session",
  close_cancel: "Would you like to cancel the download?",
  close_delete: "Also delete already downloaded files (entire folder for this tab)",
  cancel: "Cancel",
  confirm: "Confirm",
  hide_log: "Hide live log",
  show_log: "Show live log",
  log: "Live yt-dlp log",
  empty: "No tracks yet. Paste a YouTube URL and add it to the queue.",
  loading: "Loading queue…",
  concurrent: "Global concurrent downloads",
  web_auth: "This shared web app cannot open a browser on the server. Upload your own cookies.txt. Each visitor keeps a separate queue and cookie file.",
  signin_hint: "Sign in to YouTube in Settings",
  instructions_html:
    "<h2>How to use Hrvatko MP3 Downloader</h2><p><b>Playlists and single songs.</b> Paste one URL per line and click Add to Queue. Each playlist opens its own tab. Single songs go to Singles. Several tabs can download at once, up to the global limit.</p><p><b>Tab colors.</b> Pulsing cyan means downloading. Red means stopped or failed. Green means every track finished.</p><p><b>YouTube sign-in.</b> On the web app, open Settings and upload cookies.txt, then Test Sign-In. This helps with age-restricted videos and 403 blocks. Private or deleted videos owned by other people cannot be downloaded.</p><p><b>Formats.</b> MP3 320 is the default. Original keeps M4A or Opus. FLAC is lossless. downloaded.txt skips songs already saved. Update yt-dlp when downloads start failing.</p>",
};

const HR: Record<string, string> = {
  subtitle: "Preuzmite YouTube pjesme i playliste u najvišoj dostupnoj audio kvaliteti.",
  settings: "Postavke",
  youtube_in: "YouTube: prijavljeni",
  youtube_out: "YouTube: prijava",
  paste: "Zalijepite jedan YouTube URL pjesme ili playliste po retku",
  add: "Dodaj u red",
  format: "Format",
  format_mp3: "MP3 (320 kbps / najbolji VBR)",
  format_original: "Izvorni najbolji audio (M4A/Opus)",
  format_flac: "FLAC",
  archive: "Preskoči pjesme koje su već u downloaded.txt",
  update: "Ažuriraj yt-dlp",
  start: "Pokreni",
  pause: "Pauza",
  resume: "Nastavi",
  stop: "Zaustavi",
  retry: "Ponovi neuspjele",
  clear: "Očisti završene",
  singles: "Pojedinačno",
  language: "Language / Jezik",
  instructions: "Upute",
  youtube: "YouTube račun",
  general: "Općenito",
  upload: "Učitaj cookies.txt",
  test: "Provjeri prijavu",
  clear_session: "Odjava / očisti sesiju",
  close_cancel: "Želite li otkazati preuzimanje?",
  close_delete: "Također obriši već preuzete datoteke (cijelu mapu ove kartice)",
  cancel: "Odustani",
  confirm: "Potvrdi",
  hide_log: "Sakrij zapis",
  show_log: "Prikaži zapis",
  log: "Živi yt-dlp zapis",
  empty: "Još nema pjesama. Zalijepite YouTube URL i dodajte ga u red.",
  loading: "Učitavanje reda…",
  concurrent: "Ukupna istodobna preuzimanja",
  web_auth: "Ova dijeljena web aplikacija ne može otvoriti preglednik na poslužitelju. Učitajte vlastitu datoteku cookies.txt. Svaki posjetitelj ima svoj red i kolačiće.",
  signin_hint: "Prijavite se na YouTube u Postavkama",
  instructions_html:
    "<h2>Kako koristiti Hrvatko MP3 Downloader</h2><p><b>Playliste i pojedinačne pjesme.</b> Zalijepite jedan URL po retku i kliknite Dodaj u red. Svaka playlista otvara vlastitu karticu. Pojedinačne pjesme idu na Pojedinačno. Više kartica može se preuzimati odjednom, do ukupnog ograničenja.</p><p><b>Boje kartica.</b> Pulsirajuća cijan znači preuzimanje. Crvena znači zaustavljeno ili neuspjelo. Zelena znači da su sve pjesme gotove.</p><p><b>Prijava na YouTube.</b> U web aplikaciji otvorite Postavke i učitajte cookies.txt, zatim Provjeri prijavu. To pomaže kod dobnog ograničenja i greške 403. Privatni ili obrisani videozapisi drugih korisnika ne mogu se preuzeti.</p><p><b>Formati.</b> MP3 320 je zadani format. Izvorni zadržava M4A ili Opus. FLAC je bez gubitaka. downloaded.txt preskače već spremljene pjesme. Ažurirajte yt-dlp kad preuzimanja počnu padati.</p>",
};

export const WEB_STRINGS = { en: EN, hr: HR };

export function t(lang: Lang, key: string): string {
  return WEB_STRINGS[lang][key] || EN[key] || key;
}

export function webKeysMatch(): boolean {
  const en = Object.keys(EN).sort().join("\n");
  const hr = Object.keys(HR).sort().join("\n");
  return en === hr;
}
