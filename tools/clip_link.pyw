"""Windows companion for the local LinguaClip and VocabApp installations."""
import ctypes
from ctypes import wintypes as wt
from concurrent.futures import ThreadPoolExecutor
import logging
import os
from pathlib import Path
import subprocess
import sys
import time

from PyQt5.QtCore import Qt, QTimer, QLockFile
from PyQt5.QtWidgets import QApplication, QMessageBox, QPushButton

from clip_sync import APP, CLIP, DATABASE, ROOT, sync

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
user32.FindWindowW.restype = wt.HWND
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
kernel.OpenProcess.restype = wt.HANDLE
kernel.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel.CloseHandle.argtypes = [wt.HANDLE]
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.GetDpiForWindow.argtypes = [wt.HWND]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]


def window_for(title, path):
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return None
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        size = wt.DWORD(32768)
        value = ctypes.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle, 0, value, ctypes.byref(size)):
            if Path(value.value) == path:
                return hwnd
    finally:
        kernel.CloseHandle(handle)
    return None


def fingerprint():
    return sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size)
                  for p in DATABASE.glob("*") if p.suffix in (".log", ".ldb", ".sst"))


class LinkButton(QPushButton):
    def __init__(self, executor):
        super().__init__("背单词")
        self.pool = executor
        self.setWindowTitle("LinguaClip 生词同步")
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QPushButton { color: #963718; background: #fff6ee; border: 1px solid #e9bba7;
                          border-radius: 6px; font: 12px "Microsoft YaHei UI"; }
            QPushButton:hover { background: #ffdfd0; }
            QPushButton:pressed { background: #f7b498; }
        """)
        self.clicked.connect(self.open_vocab)
        self.hwnd = None
        self.position = None
        self.last_seen = time.monotonic()
        self.last_check = self.last_sync = 0
        self.previous = None
        self.future = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_link)
        self.timer.start(160)
        self.update_link()

    def open_vocab(self):
        try:
            desktop = ROOT / "tools/desktop/bin/Shibei.exe"
            if desktop.is_file():
                subprocess.Popen([str(desktop), "--review"], cwd=ROOT)
                self.last_sync = 0
                return
            existing = window_for("背单词", APP)
            if existing:
                if user32.IsIconic(existing):
                    user32.ShowWindow(existing, 9)
                user32.SetForegroundWindow(existing)
            else:
                subprocess.Popen([str(APP), "--linguaclip"], cwd=APP.parent)
            self.last_sync = 0
        except OSError as error:
            QMessageBox.warning(self, "无法打开背单词", str(error))

    def update_link(self):
        now = time.monotonic()
        if not self.hwnd or not user32.IsWindow(self.hwnd):
            self.hwnd = window_for("LinguaClip", CLIP)
            if not self.hwnd:
                self.hide()
                if now - self.last_seen > 15:
                    QApplication.quit()
                return
            self.position = None
        self.last_seen = now
        if self.future is not None and self.future.done():
            try:
                count = self.future.result()
                self.setText(f"背单词 · {count}")
                self.setToolTip(f"已同步 {count} 个生词，点击打开 VocabApp")
            except Exception:
                logging.exception("Word sync failed")
                self.setText("背单词 · !")
                self.setToolTip("同步暂时失败，将自动重试。点击可打开 VocabApp")
                self.previous = None
            self.future = None
        if now - self.last_check >= 3 and self.future is None:
            self.last_check = now
            try:
                stamp = fingerprint()
                if stamp and (self.previous != stamp or now - self.last_sync >= 60):
                    self.previous = stamp
                    self.last_sync = now
                    self.future = self.pool.submit(sync)
            except OSError:
                self.previous = None
        rect, client = wt.RECT(), wt.POINT()
        hwnd = self.hwnd
        if (not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd)
                or not user32.GetWindowRect(hwnd, ctypes.byref(rect))
                or not user32.ClientToScreen(hwnd, ctypes.byref(client))):
            self.hide()
            return
        scale = (user32.GetDpiForWindow(hwnd) or 96) / 96
        if client.y - rect.top < 22 * scale or rect.right - rect.left < 400 * scale:
            self.hide()
            return
        position = (rect.right - round(269 * scale), client.y - round(27 * scale),
                    round(105 * scale), round(23 * scale))
        if position != self.position or not self.isVisible():
            self.position = position
            if not self.isVisible():
                self.show()
                # Qt creates the native handle and sets its owner on first show.
                user32.SetWindowLongPtrW(int(self.winId()), -8, self.hwnd)
            user32.SetWindowPos(int(self.winId()), None, *position, 0x0010)


if __name__ == "__main__":
    logging.basicConfig(filename=ROOT / "logs/linguaclip-sync.log", encoding="utf-8",
                        format="%(asctime)s %(message)s")
    # Qt's wheel-generated qt.conf loses non-ASCII characters in this installation path.
    plugins = Path(sys.prefix) / "Lib/site-packages/PyQt5/Qt5/plugins"
    QApplication.setLibraryPaths([str(plugins)])
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(str(ROOT / "logs/clip-link.lock"))
    lock.setStaleLockTime(0)
    if not window_for("LinguaClip", CLIP):
        subprocess.Popen([str(CLIP)], cwd=CLIP.parent)
    else:
        owner = window_for("LinguaClip", CLIP)
        if user32.IsIconic(owner):
            user32.ShowWindow(owner, 9)
        user32.SetForegroundWindow(owner)
    if lock.tryLock(0):
        with ThreadPoolExecutor(max_workers=1) as pool:
            button = LinkButton(pool)
            app.exec_()
            try:
                sync()
            except Exception:
                logging.exception("Final sync failed")
        lock.unlock()
