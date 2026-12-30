"""Render a silent 1080p walkthrough with real GhostWrite widgets and cached inference."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter, QPen,
    QRadialGradient, QTextCursor,
)
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QSystemTrayIcon, QTextEdit

from ghostwrite import app
from ghostwrite.core import preferences
from ghostwrite.models.model_manager import is_model_downloaded
from ghostwrite.ui.theme import ThemeManager

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/media"
FPS = 24
FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
MAIL = "hey sam, can you send the revised quote by 3 pm on Thursday?"
NOTE = "The 12 boxes costs $48 each."
RETRY = "Make it a polite request starting with Hello Sam."
W, H = 1920, 1080


def canvas(w=W, h=H):
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    return image


def label(p, x, y, text, size, color="#ffffff", weight=500, center=False):
    font = QFont(QApplication.font().family())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    p.setFont(font)
    p.setPen(QColor(color))
    if center:
        x -= p.fontMetrics().horizontalAdvance(text) / 2
    p.drawText(QPointF(x, y), text)


def rect(p, x, y, w, h, radius, color):
    p.setBrush(QColor(color))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)


def background():
    image = canvas()
    p = QPainter(image)
    gradient = QLinearGradient(0, 0, W, H)
    gradient.setColorAt(0, QColor("#101326"))
    gradient.setColorAt(1, QColor("#141231"))
    p.fillRect(image.rect(), gradient)
    for x, y, r, color in [(1450, 220, 1000, "#694ef0"), (1720, 930, 920, "#0c96dc"),
                            (780, 1140, 660, "#483699")]:
        g = QRadialGradient(x, y, r)
        g.setColorAt(0, QColor(color))
        g.setColorAt(1, QColor("#00000000"))
        p.fillRect(image.rect(), g)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#24ffffff"), 1.5))
    for radius in range(485, 1050, 96):
        p.drawEllipse(QPointF(1440, 520), radius, radius)
    p.end()
    return image


def capture(widget):
    # Render vector controls at twice their layout resolution.
    QApplication.processEvents()
    image = canvas(widget.width() * 2, widget.height() * 2)
    p = QPainter(image)
    p.scale(2, 2)
    widget.render(p)
    p.end()
    return image


def editor(text, mail, selection):
    edit = QTextEdit() if mail else QPlainTextEdit()
    edit.resize(540, 130)
    edit.setStyleSheet("background: white; color: #172240; font-size: 22px; border: none;"
                       "selection-background-color: #c2d9ff; selection-color: #162342;")
    edit.setPlainText(text)
    edit.show()
    cursor = edit.textCursor()
    cursor.setPosition(selection, QTextCursor.MoveMode.KeepAnchor)
    edit.setTextCursor(cursor)
    image = canvas(1240, 594)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect(p, 0, 0, 1240, 594, 36, "#ffffff")
    label(p, 78, 96, "New message" if mail else "Meeting notes", 46, "#142142", 600)
    label(p, 80, 173, "To     Sam" if mail else "Today     /     Team update", 32, "#576886")
    rect(p, 80, 218, 1080, 2, 1, "#dfe5f2")
    p.drawImage(80, 264, capture(edit))
    p.end()
    edit.close()
    return image


def wait_for(test):
    deadline = time.perf_counter() + 60
    while not test():
        if time.perf_counter() > deadline:
            raise TimeoutError("Timed out waiting for local inference")
        QTest.qWait(5)


def record(gw):
    scenes = []

    def scene(title, note, keys, frames):
        scenes.append((title, note, keys, frames))

    def generate(action):
        samples = []
        start = time.perf_counter()
        action()
        wait_for(lambda: gw._preview is not None and gw._preview.isVisible())
        window = gw._preview
        window._close_btn.clearFocus()
        while gw._generating:
            if time.perf_counter() - start > 60:
                raise TimeoutError("Rewrite stalled")
            samples.append((time.perf_counter() - start, capture(window)))
            QTest.qWait(32)
        QTest.qWait(170)
        if not window._done_btn.isEnabled() or not window._stats.isVisible():
            raise RuntimeError("No completed draft")
        print(window._stats.text(), window._result_box.toPlainText(), flush=True)
        end = time.perf_counter() - start
        return [(samples[i+1][0] - t if i+1 < len(samples) else end-t, pic)
                for i, (t, pic) in enumerate(samples)] + [(3.4, capture(window))]

    def palette(text, command):
        # Supply a synthetic selection at the same signal boundary as WM_HOTKEY.
        gw._hotkey.triggered.emit(text)
        popup = gw._popup
        QTest.qWait(220)
        frames = [(1.1, capture(popup))]
        for char in command:
            QTest.keyClicks(popup._input, char)
            frames.append((0.17, capture(popup)))
        frames.append((1.3, capture(popup)))
        return frames

    def submit():
        QTest.keyClick(gw._popup._input, Qt.Key.Key_Return)

    scene("Select your|draft.", "Start in the app you already use.", ["Ctrl", "Alt", "G"],
          [(1.2, editor(MAIL, True, 0))] +
          [(0.04, editor(MAIL, True, i)) for i in range(1, len(MAIL), 2)] +
          [(2.1, editor(MAIL, True, len(MAIL)))])
    scene("Choose a|tone.", "Use a command or your own words.", ["/formal", "Enter"],
          palette(MAIL, "/formal"))
    scene("Watch the|rewrite.", "Qwen runs locally on your CPU.", [], generate(submit))
    v = gw._preview
    v._changes_btn.click()
    scene("Check every|change.", "Green adds words. Red crosses them out.", ["Ctrl", "D"],
          [(4.6, capture(v))])
    v._changes_btn.click()
    v._retry_btn.click()
    frames = [(0.7, capture(v))]
    for char in RETRY:
        QTest.keyClicks(v._retry_input, char)
        frames.append((0.055, capture(v)))
    scene("Give it a|follow-up.", "Refine the draft in plain English.", ["Ctrl", "R"],
          frames + [(1.6, capture(v))])
    scene("Keep the|details.", "Check the name, time and deadline.", [],
          generate(lambda: QTest.keyClick(v._retry_input, Qt.Key.Key_Return)))
    # Copy and paste within the demo only. Never use the system clipboard.
    with patch.object(v._clipboard, "copy_to_clipboard") as copy:
        v._done_btn.click()
        answer = copy.call_args.args[0]
    scene("Back to|your draft.", "Copy when you’re happy with the result.", ["Ctrl", "Enter"],
          [(0.85, capture(v)), (3.2, editor(answer, True, 0))])
    QTest.qWait(950)
    ThemeManager.set_light(True)
    scene("Editing|notes?", "The same shortcut works across apps.", ["Ctrl", "Alt", "G"],
          [(2.6, editor(NOTE, False, len(NOTE)))])
    scene("Fix the|grammar.", "Try a quick correction in light mode.", ["/fix", "Enter"],
          palette(NOTE, "/fix"))
    scene("Ready to|copy.", "Review the result or edit it yourself.", [], generate(submit))
    return scenes


def render(scenes, logo):
    bg = background()
    dest = OUT / "ghostwrite.mp4"
    command = [FF, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
               "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(dest)]
    count = 0
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        def push(image, copies=1):
            nonlocal count
            data = image.constBits().asstring(image.sizeInBytes())
            for _ in range(copies):
                encoder.stdin.write(data)
                count += 1

        def card(time_in, closing=False):
            im = bg.copy()
            p = QPainter(im)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(0, (1-time_in)*35)
            p.setOpacity(time_in)
            p.drawImage(QRectF(840, 240, 240, 240), logo)
            label(p, 960, 650, "GhostWrite", 136, weight=600, center=True)
            label(p, 960, 747, "Write better. Anywhere. Offline.", 52, "#edf1ff", center=True)
            label(p, 960, 878, "Windows  x64     /     Python     /     Qwen2.5" if not closing
                  else "Select text and press Ctrl + Alt + G", 32, "#c1dbff", center=True)
            p.end()
            return im

        for i in range(18):
            push(card(1-(1-i/18)**3))
        push(card(1), 3*FPS)
        report = json.loads((ROOT / "benchmarks/phase3-fast.json").read_text(encoding="utf8"))
        scenes.append(("Local by|design.", "Fast model on an Intel Core i5-11300H.", [], [(5, None)]))
        for index, (title, note, keys, frames) in enumerate(scenes, 1):
            print(index, title, round(count/FPS, 2), flush=True)
            start = count
            duration = 0
            for seconds, pic in frames:
                duration += seconds
                stop = start + round(duration * FPS)
                while count < stop:
                    t = min(1, (count-start+1)/12)
                    ease = 1-(1-t)**3
                    im = bg.copy()
                    p = QPainter(im)
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                    p.drawImage(QRectF(96, 70, 58, 58), logo)
                    label(p, 172, 112, "GhostWrite", 37, weight=600)
                    p.setOpacity(0.55 + 0.45*ease)
                    p.translate(0, 22*(1-ease))
                    label(p, 102, 330, f"{index:02}   /   {len(scenes):02}", 30, "#9bcaff", 600)
                    for j, line in enumerate(title.split("|")):
                        label(p, 96, 461+j*104, line, 90, weight=600)
                    label(p, 100, 654, note, 28, "#d5dcfa")
                    x = 100
                    for key in keys:
                        width = 58 + 17 * len(key)
                        rect(p, x, 731, width, 68, 16, "#314060")
                        label(p, x+width/2, 776, key, 30, center=True)
                        x += width+14
                    if pic is not None:
                        scale = min(1080/pic.width(), 954/pic.height())
                        w, h = pic.width()*scale, pic.height()*scale
                        x, y = 1290-w/2, 535-h/2
                        for j in range(1, 32, 3):
                            rect(p, x-j, y+14-j, w+2*j, h+2*j, 22+j, "#09051232")
                        p.drawImage(QRectF(x, y, w, h), pic)
                    else:
                        rect(p, 780, 210, 975, 645, 40, "#ea13172d")
                        for j, (number, desc) in enumerate([
                                ("398 MB", "Qwen2.5 0.5B model file"),
                                (f"{report['first_ms']:.0f} ms", "Median first chunk"),
                                (f"{report['total_ms']:.0f} ms", "Median complete rewrite")]):
                            label(p, 845, 360+160*j, number, 71, weight=600)
                            label(p, 1205, 354+160*j, desc, 33, "#d5dcfa")
                        label(p, 845, 797, "20 short edits repeated 3 times. Service timings only.", 28, "#aad4ff")
                    rect(p, 100, 990, 500, 5, 2, "#344264")
                    rect(p, 100, 990, 500*index/len(scenes), 5, 2, "#86c7ff")
                    p.end()
                    push(im, 1 if t < 1 else stop-count)
        push(card(1, True), 4*FPS)
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("Encoding failed")
    print("Duration", count/FPS)
    subprocess.run([FF, "-loglevel", "error", "-y", "-ss", "7", "-t", "13", "-i", str(dest),
                    "-filter_complex", "fps=8,scale=800:-1:flags=lanczos,split[a][b];"
                    "[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
                    "-loop", "0", str(OUT / "preview.gif")], check=True)


if __name__ == "__main__":
    if not FF or not is_model_downloaded("fast"):
        raise SystemExit("Set FFMPEG and install the verified Fast model first.")
    OUT.mkdir(parents=True, exist_ok=True)
    qt = QApplication([])
    qt.setQuitOnLastWindowClosed(False)
    for name in ("SegUIVar", "segoeui", "seguisb", "segoeuib", "seguisym"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["SystemRoot"]) / "Fonts" / (name+".ttf")))
    with tempfile.TemporaryDirectory() as tmp, patch.object(preferences, "path", return_value=Path(tmp)/"prefs.json"), \
            patch.object(QSystemTrayIcon, "show"), patch("urllib.request.urlopen", side_effect=AssertionError):
        preferences.save(dict(preferences.load(), stats=True))
        gw = app.GhostWrite(qt)
        try:
            app.llm_service.load(tier="fast")
            gw._active, gw._ready = "fast", True
            scenes = record(gw)
            logo = qt.windowIcon().pixmap(256).toImage()
        finally:
            gw.shutdown()
        render(scenes, logo)
