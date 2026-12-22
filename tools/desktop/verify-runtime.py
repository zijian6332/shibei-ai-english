"""Import the service without running it or connecting to the live database."""
import importlib.util
import os
from pathlib import Path
import site
import sys

runtime = Path(sys.executable).resolve().parent
data = Path(sys.argv[1]).resolve()
tools = runtime.parents[2]
os.environ.update(SHIBEI_VOCAB_DATA=str(data),SHIBEI_LIBRARY_DB=str(runtime/"verification-disabled.sqlite"))
assert sys.flags.isolated and not site.ENABLE_USER_SITE
assert Path(sys.prefix).resolve()==Path(sys.base_prefix).resolve()==runtime
for entry in sys.path:
    p=Path(entry).resolve()
    assert p.is_relative_to(runtime) or p in {tools,tools/"desk"},p
for name in ("pip","PyQt5","PySide6"):
    assert importlib.util.find_spec(name) is None
import server
import fsrs
import nltk
import numpy
import onnxruntime
import pymupdf
import requests
import trafilatura
import yt_dlp
import vocab_core
import word_forms
from playwright.sync_api import sync_playwright
assert vocab_core.DATA.resolve()==data
assert (data/"bank.json").is_file()
assert server.app and Path(server.__file__).resolve()==tools/"desk/server.py"
with sync_playwright() as p:
    assert p.chromium.name=="chromium"
for imported in list(sys.modules.values()):
    filename=getattr(imported,'__file__',None)
    if not filename:
        continue
    path=Path(filename).resolve()
    assert path.is_relative_to(runtime) or path.is_relative_to(tools/"desk") or path.parent==tools or path==Path(__file__).resolve(),path
print("PASS isolated runtime, server, dictionary, scheduler, NLP, PDF, ONNX, yt-dlp, Playwright")
