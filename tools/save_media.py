import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

root = Path(__file__).resolve().parent.parent
url = sys.argv[1] if len(sys.argv) > 1 else input("Paste public video / audio URL (Enter): ").strip()
parts = urlparse(url)
if parts.scheme not in ("http", "https") or not parts.netloc:
    raise SystemExit("Please enter an HTTP(S) URL.")
folder = root / "01_入门视频" / "自选资料"
folder.mkdir(parents=True, exist_ok=True)
target = os.environ.get("STUDY_ITEM", "")
template = target if re.fullmatch("[a-f0-9]{24}", target) else "%(title).120B [%(id)s]"
command = [sys.executable, "-m", "yt_dlp", "--no-playlist", "--js-runtimes", "node", "--socket-timeout", "30",
           "--retries", "1", "--ffmpeg-location", str(root / "tools" / "bin"),
           "--format", "b[ext=mp4][height<=720]/b[ext=mp4]/b",
           "--write-subs", "--write-auto-subs", "--sub-langs", "en,en-US,en-GB,en-orig",
           "--convert-subs", "srt", "--write-info-json", "--no-overwrites",
           "--restrict-filenames", "--download-archive", str(root / "config" / "media_archive.txt"),
           "-o", str(folder / (template + ".%(ext)s")), "--", url]
print("Downloading a public source; choose content that permits local saving.")
raise SystemExit(subprocess.call(command))
