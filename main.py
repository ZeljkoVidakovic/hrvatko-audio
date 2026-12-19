"""Launch Hrvatko MP3 Downloader."""

import sys

if sys.platform == "win32":
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Hrvatko.MP3Downloader.0.3")
    except Exception:
        pass

from hrvatko.app import main

if __name__ == "__main__":
    raise SystemExit(main())
