"""Capture real GhostWrite widgets offscreen, then render the MP4 and GIF."""

import argparse
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "1"

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFontDatabase, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from ghostwrite import app
from ghostwrite.core import preferences
from ghostwrite.models.model_manager import is_model_downloaded
from ghostwrite.ui.theme import ThemeManager
from demo_audio import soundtrack
from demo_motion import Film, MAIL, RETRY, canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/media"
FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg")


def capture(widget):
    # Oversample the actual Qt window so the camera can push in on text.
    image = canvas(widget.width() * 3, widget.height() * 3)
    with QPainter(image) as painter:
        painter.scale(3, 3)
        widget.render(painter)
    return image


def point(window, child):
    pos = child.mapTo(window, child.rect().center())
    return pos.x(), pos.y()


def generate(gw, action):
    """Collect visible chunks with the original arrival times, before encoding."""
    start = time.perf_counter()
    action()
    while not (gw._preview and gw._preview.isVisible()):
        if time.perf_counter() - start > 10:
            raise TimeoutError("The command did not open a preview")
        QTest.qWait(3)
    window = gw._preview
    # The compositor supplies the window opening transition.
    window._fade_in.stop()
    window._opacity = 1
    window._close_btn.clearFocus()
    samples = []
    last = None
    while gw._generating:
        stamp = time.perf_counter() - start
        if stamp > 60:
            raise TimeoutError("Generation stalled")
        current = window._result_box.toPlainText()
        if last != current:
            samples.append((stamp, capture(window)))
            last = current
        QTest.qWait(4)
    end = time.perf_counter() - start
    QTest.qWait(50)
    if not window._done_btn.isEnabled() or not window._stats.isVisible():
        raise RuntimeError("No completed rewrite")
    window._close_btn.clearFocus()
    samples.append((end, capture(window)))
    print(window._stats.text(), window._result_box.toPlainText(), flush=True)
    return samples


def record(gw):
    gw._hotkey.triggered.emit(MAIL)
    popup = gw._popup
    QTest.qWait(230)
    palettes = [capture(popup)]
    for key in "/f":
        QTest.keyClicks(popup._input, key)
        QTest.qWait(20)
        palettes.append(capture(popup))
    commands = popup._command_list
    row = next(i for i in range(commands.count())
               if commands.item(i).data(Qt.ItemDataRole.UserRole) == "/formal")
    commands.setCurrentRow(row)
    hit = commands.visualItemRect(commands.item(row)).center()
    hit.setX(86)
    at = commands.viewport().mapTo(popup, hit)
    palettes.append(capture(popup))
    left = Qt.MouseButton.LeftButton
    first = generate(gw, lambda: QTest.mouseClick(commands.viewport(), left, pos=hit))
    window = gw._preview
    buttons = {"formal": (at.x(), at.y()), "changes": point(window, window._changes_btn),
               "retry": point(window, window._retry_btn)}
    window._changes_btn.click()
    QTest.qWait(30)
    changes = capture(window)
    buttons["copy"] = point(window, window._done_btn)
    buttons["edit"] = point(window, window._changes_btn)
    # The GIF takes the first draft. Prevent auto-close so the MP4 can continue.
    original_label = window._done_btn.text()
    with patch.object(window._clipboard, "copy_to_clipboard") as copy, patch.object(QTimer, "singleShot"):
        window._done_btn.click()
        answer = copy.call_args.args[0]
        QTest.qWait(240)
        short_copy = capture(window)
    window._done_btn.setText(original_label)
    window._done_btn.setEnabled(True)
    window._retry_btn.setEnabled(True)
    window._changes_btn.click()
    window._retry_btn.click()
    QTest.qWait(30)
    retry = [capture(window)]
    for key in RETRY:
        QTest.keyClicks(window._retry_input, key)
        retry.append(capture(window))
    second = generate(gw, lambda: QTest.keyClick(window._retry_input, Qt.Key.Key_Return))
    buttons["done"] = point(window, window._done_btn)
    with patch.object(window._clipboard, "copy_to_clipboard") as copy:
        window._done_btn.click()
        result = copy.call_args.args[0]
        QTest.qWait(240)
        copied = capture(window)
    for draft in (answer, result):
        if not all(word in draft.lower() for word in ("sam", "quote", "thursday", "3 pm")):
            raise ValueError("Review the generated example before publishing")
    return dict(palettes=palettes, buttons=buttons, first=first, changes=changes,
                retry=retry, second=second, copied=copied, short_copy=short_copy, answer=answer, result=result)


def encode(film, tmp, gif):
    fps = 15 if gif else 60
    width, height = (800, 450) if gif else (1920, 1080)
    target = tmp / ("preview.gif" if gif else "ghostwrite.mp4")
    args = [FF, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
    if gif:
        args += ["-filter_complex", "split[a][b];[a]palettegen=stats_mode=diff:max_colors=160[p];"
                 "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle", "-loop", "0"]
    else:
        track = tmp / "sound.wav"
        soundtrack(track, film.duration, film.sounds)
        args += ["-i", str(track), "-c:a", "aac", "-b:a", "160k", "-c:v", "libx264",
                 "-preset", "fast", "-crf", "19.5", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    with subprocess.Popen(args + [str(target)], stdin=subprocess.PIPE) as encoder:
        try:
            for i in range(round(film.duration * fps)):
                if i % (5*fps) == 0:
                    print(target.name, i//fps, "seconds", flush=True)
                frame = film.frame(i/fps, width, height)
                encoder.stdin.write(frame.constBits().asarray(frame.sizeInBytes()))
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg failed")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", action="store_true", help="Render selected frames under build/proof")
    args = parser.parse_args()
    if (not args.proof and not FF) or not is_model_downloaded("fast"):
        raise SystemExit("Set FFMPEG and install the verified Fast model first.")
    qt = QApplication([])
    qt.setQuitOnLastWindowClosed(False)
    qt.setCursorFlashTime(0)
    for name in ("SegUIVar", "segoeui", "seguisb", "segoeuib", "seguisym"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["SystemRoot"]) / "Fonts" / (name+".ttf")))
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as work, \
            patch.object(preferences, "path", return_value=Path(work)/"prefs.json"), \
            patch.object(QSystemTrayIcon, "show"), patch("urllib.request.urlopen", side_effect=AssertionError):
        preferences.save(dict(preferences.load(), stats=True, light=True))
        gw = app.GhostWrite(qt)
        try:
            ThemeManager.set_light(True)
            app.llm_service.load(tier="fast")
            gw._active, gw._ready = "fast", True
            take = record(gw)
            logo = qt.windowIcon().pixmap(256).toImage()
        finally:
            gw.shutdown()
        outputs = []
        for gif in (False, True):
            film = Film(take, logo, gif)
            print("duration", film.duration, "buttons", take["buttons"], flush=True)
            if args.proof:
                proof = ROOT/"build/proof"
                proof.mkdir(exist_ok=True)
                for i in range(int(film.duration * 2)):
                    film.frame(i/2, 960, 540).save(str(proof / f"{'gif' if gif else 'vid'}{i:03}.png"))
            else:
                outputs.append(encode(film, Path(work), gif))
        OUT.mkdir(parents=True, exist_ok=True)
        for file in outputs:
            file.replace(OUT / file.name)


if __name__ == "__main__":
    main()
