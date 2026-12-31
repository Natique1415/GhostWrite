"""Camera, cursor and synthetic mail editor for the GhostWrite screencast."""

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient,
                         QPainter, QPainterPath, QPen, QRadialGradient)

MAIL = "hey sam, can you send the revised quote by 3 pm on Thursday?"
RETRY = "Start with Hello Sam and ask politely"
INK = "#192340"
BLUE = "#2864ed"
NO_PEN = Qt.PenStyle.NoPen
SMOOTH = Qt.TransformationMode.SmoothTransformation
TEXT_X, BASELINE = 200, 302
PAL = (301, 129, 1.13)
PREVIEW = (302.1, 72, 1.09)


def canvas(w, h):
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    return image


def quality(p):
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                     | QPainter.RenderHint.SmoothPixmapTransform)


def ease(t, start, end):
    x = min(1, max(0, (t-start)/(end-start)))
    return x*x*x*(10 + x*(-15 + 6*x))


def motion(t, keys):
    """Move smoothly between timed camera or pointer positions."""
    a, *left = keys[0]
    for b, *right in keys[1:]:
        if t < b:
            u = ease(t, a, b)
            return [x + u*(y-x) for x, y in zip(left, right)]
        a, left = b, right
    return left


def font(size, weight=400):
    f = QFont("Segoe UI")
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def label(p, x, y, text, size, ink=INK, weight=400, center=False):
    p.setFont(font(size, weight))
    p.setPen(QColor(ink))
    if center:
        x -= QFontMetricsF(p.font()).horizontalAdvance(text)/2
    p.drawText(QPointF(x, y), text)


def box(p, x, y, w, h, r, fill):
    p.setPen(NO_PEN)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def line(p, points, color, width=1.8):
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline([QPointF(x, y) for x, y in points])


def shadow(p, x, y, w, h, r, radius=32):
    for i in range(22, 0, -1):
        s = i/22 * radius
        box(p, x-s, y-s+radius*.37, w+2*s, h+2*s, r+s, QColor(18, 36, 90, 1+int(6*(1-i/22)**2)))


def backdrop(night):
    img = canvas(1920, 1080)
    with QPainter(img) as p:
        quality(p)
        p.scale(1.5, 1.5)
        base = QLinearGradient(50, 0, 1190, 720)
        base.setColorAt(0, QColor("#121b3d" if night else "#e4efff"))
        base.setColorAt(1, QColor("#0f142b" if night else "#eeefff"))
        p.fillRect(QRectF(0, 0, 1280, 720), base)
        for x, y, r, day, dark in [
                (1112, 687, 652, "#c3caff", "#282064"),
                (1078, -120, 650, "#fff9ff", "#1d245a"),
                (112, 614, 560, "#b9f2fb", "#0a446c"),
                (445, 246, 440, "#fafcff", "#1a326b")]:
            g = QRadialGradient(x, y, r)
            c = QColor(dark if night else day)
            g.setColorAt(0, c)
            c.setAlpha(0)
            g.setColorAt(1, c)
            p.fillRect(QRectF(0, 0, 1280, 720), g)
        p.translate(640, 360)
        p.rotate(-19)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 24 if night else 166), 1.1))
        for r in (565, 682, 810):
            p.drawEllipse(QPointF(0, 0), r, r*.52)
        for r, a in ((565, 3.67), (682, .1), (810, 5.06), (682, 2.75), (565, 1.08)):
            p.setBrush(QColor("#b2cbff" if night else "#91adfb"))
            p.drawEllipse(QPointF(r*math.cos(a), r*.52*math.sin(a)), 4, 4)
    return img


def toolbar(p):
    """Vector controls, drawn at the same resolution as the compose window."""
    box(p, 198, 552, 135, 46, 23, BLUE)
    label(p, 242, 581, "Send", 18, "white", 600, True)
    line(p, [(283, 563), (283, 587)], "#719bff", 1)
    line(p, [(298, 573), (303, 578), (308, 573)], "white", 2)
    c = "#495673"
    label(p, 364, 581, "Aa", 19, c, 600)
    line(p, [(364, 585), (386, 585)], c)
    path = QPainterPath(QPointF(413, 579))
    path.lineTo(426, 566)
    path.cubicTo(433, 559, 441, 569, 434, 576)
    path.lineTo(425, 585)
    path.cubicTo(421, 589, 415, 583, 419, 579)
    path.lineTo(430, 568)
    p.drawPath(path)
    p.save()
    p.translate(475, 575)
    p.rotate(-38)
    for x in (-12, 1):
        p.drawRoundedRect(QRectF(x, -5, 11, 10), 5, 5)
    line(p, [(-5, 0), (5, 0)], c)
    p.restore()
    p.drawRoundedRect(QRectF(514, 565, 22, 20), 3, 3)
    p.drawEllipse(QPointF(521, 571), 1.8, 1.8)
    line(p, [(515, 582), (522, 576), (526, 579), (531, 574), (535, 578)], c)
    line(p, [(1058, 570), (1059, 585), (1073, 585), (1074, 570)], c)
    line(p, [(1056, 568), (1076, 568)], c)
    line(p, [(1063, 564), (1069, 564)], c)
    for x in (1064, 1068):
        line(p, [(x, 573), (x, 581)], c, 1.5)


def mail_editor():
    img = canvas(2560, 1440)
    with QPainter(img) as p:
        quality(p)
        p.scale(2, 2)
        shadow(p, 158, 74, 964, 572, 22, 47)
        box(p, 158, 74, 964, 572, 22, "#ffffff")
        box(p, 158, 74, 964, 66, 22, "#f5f8ff")
        box(p, 158, 114, 964, 26, 0, "#f5f8ff")
        label(p, 198, 115, "New message", 22, INK, 600)
        c = "#62708b"
        line(p, [(978, 113), (991, 113)], c)
        for x, d in [(1020, 1), (1034, -1)]:
            y = 107 + 7*d
            line(p, [(x, y-6*d), (x, y), (x+6*d, y)], c)
        line(p, [(1020, 114), (1034, 100)], c)
        line(p, [(1064, 101), (1076, 113)], c)
        line(p, [(1064, 113), (1076, 101)], c)
        label(p, 200, 180, "To", 18, c)
        box(p, 242, 153, 202, 39, 20, "#eff4ff")
        box(p, 248, 158, 29, 29, 15, "#c7dcff")
        label(p, 262, 178, "S", 15, "#254c96", 600, True)
        label(p, 286, 178, "sam@example.com", 16, "#24365c")
        label(p, 1012, 180, "Cc    Bcc", 17, c)
        label(p, 200, 235, "Revised quote", 19, INK, 600)
        for y in (203, 255, 525):
            line(p, [(200, y), (1080, y)], "#e3e8f1", 1)
        label(p, 200, 369, "Thanks,", 21)
        label(p, 200, 400, "Alex", 21)
        toolbar(p)
    return img


def keys(p, t, labels, start, end):
    alpha = ease(t, start, start+.18) * (1-ease(t, end-.22, end))
    if not alpha:
        return
    p.save()
    p.setOpacity(alpha)
    width = 74*len(labels)+18
    p.translate(640-width/2, 563+13*(1-alpha))
    shadow(p, 0, 0, width, 78, 22, 22)
    box(p, 0, 0, width, 78, 22, "#18223d")
    for i, key in enumerate(labels):
        x = 14+74*i
        progress = ease(t, start+.1*i, start+.1*i+.12)
        y = 10 + 4*progress
        box(p, x, 16, 64, 52, 11, "#526184")
        box(p, x, y, 64, 51, 11, "#e8eeff" if i < len(labels)-1 else "#5284ff")
        label(p, x+32, y+33, key, 22, INK if i < len(labels)-1 else "white", 600, True)
    p.restore()


def cursor(p, t, path, events):
    x, y = motion(t, path)
    p.save()
    p.translate(x, y)
    radius = 8
    for at in events:
        age = t-at
        if -.10 <= age < .15:
            radius -= 2.7 * math.cos(age*math.pi*3)**2
        if 0 <= age < .48:
            u = age/.48
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(36, 107, 255, round(190*(1-u))), 2.5))
            r = 9 + 25*(1-(1-u)**2)
            p.drawEllipse(QPointF(), r, r)
    p.setPen(NO_PEN)
    for r, a in [(19, 22), (14, 27)]:
        p.setBrush(QColor(22, 91, 253, a))
        p.drawEllipse(QPointF(), r, r)
    p.setPen(QPen(QColor("white"), 2.1))
    p.setBrush(QColor("#2467ff"))
    p.drawEllipse(QPointF(), radius, radius)
    p.restore()

class Film:
    def __init__(self, take, logo, gif):
        self.take = take
        self.logo = logo
        self.gif = gif
        self.sky, self.night = backdrop(False), backdrop(True)
        self.mail = mail_editor()
        self.measure = QFontMetricsF(font(21))
        self.length = self.measure.horizontalAdvance(MAIL)
        self.start = 0 if gif else 1.85
        self.drag, self.select, self.hot, self.open, self.slash, self.f, self.run = (
            (.65, 1.55, 1.82, 2.56, 3.03, 3.31, 4.33) if gif else
            (1.42, 2.73, 3.15, 4.27, 5.14, 5.57, 7.06))
        read = self.run + take["first"][-1][0]
        self.diff = read + (1.47 if gif else 2.42)
        self.back = self.diff + (1.95 if gif else 3.28)
        self.retry = self.back + .82
        rng = random.Random(1415)
        self.taps = []
        at = self.retry + .55
        for char in RETRY:
            self.taps.append(at)
            at += rng.uniform(.11, .18) if char == " " else rng.uniform(.045, .105)
        self.enter = self.taps[-1] + .76
        end = self.enter + take["second"][-1][0]
        self.copy = self.back if gif else end + 2.63
        self.close = self.copy + (.66 if gif else .85)
        self.paste = self.close + (1.03 if gif else 1.45)
        self.outro = self.paste + (2.1 if gif else 2.58)
        self.duration = self.start + self.outro + (.55 if gif else 2.93)
        self.clicks = [self.drag, self.run, self.diff, self.copy]
        ticks = [self.slash, self.f, self.select]
        if not gif:
            self.clicks.extend([self.back, self.retry])
            ticks.extend(self.taps)
        self.sounds = [(t+self.start, "click") for t in self.clicks]
        self.sounds += [(t+self.start, "tap") for t in ticks]
        self.sounds += [(t+self.start, "key") for t in (self.hot+.18, self.enter, self.paste)]
        self.sounds += [(t+self.start, "open") for t in (self.open, self.close)]
        self.plan(read, end)
        plate = canvas(1280, 720)
        with QPainter(plate) as p:
            quality(p)
            self.editor(p, self.open, MAIL)
        self.blur = plate.scaledToWidth(128, SMOOTH).scaledToWidth(1280, SMOOTH)

    def plan(self, read, end):
        # Button targets are measured from the captured windows, including the diff layout.
        def target(key):
            x, y, s = PAL if key == "formal" else PREVIEW
            u, v = self.take["buttons"][key]
            return x + u*s, y + v*s

        self.path = [
            (0, 925, 460), (self.drag-.12, TEXT_X, BASELINE-7), (self.drag, TEXT_X, BASELINE-7),
            (self.select, TEXT_X+self.length, BASELINE-7),
            (self.hot+.15, TEXT_X+self.length+24, 309), (self.open+.18, 935, 395),
            (self.slash+.1, 812, 404), (self.run-.18, *target("formal")),
            (self.run+.05, *target("formal")), (read+.33, 464, 434),
            (self.diff-1, 464, 434), (self.diff-.16, *target("changes")),
            (self.diff+.12, *target("changes"))]
        self.camera = [
            (0, 640, 360, 1), (self.drag, 484, 319, 1.39),
            (self.select+.15, 610, 316, 1.44), (self.open-.08, 640, 360, 1.02),
            (self.slash, 640, 385, 1.14), (self.f, 640, 385, 1.14),
            (self.run-.14, 598, 307, 1.40), (self.run, 598, 307, 1.40),
            (read+.33, 640, 346, 1.14),
            (self.diff-.4, 640, 347, 1.16), (self.diff+.04, 640, 347, 1.16),
            (self.diff+(.67 if self.gif else .96), 603, 219, 1.65),
            (self.back-(.75 if self.gif else 1.15), 603, 219, 1.65),
            (self.back-.02, 640, 358, 1.12)]
        if not self.gif:
            self.path += [
                (self.back-1, 436, 521), (self.back-.14, *target("edit")),
                (self.back+.08, *target("edit")), (self.retry-.13, *target("retry")),
                (self.retry+.1, *target("retry")), (self.retry+.94, 661, 603),
                (self.enter, 661, 603), (end+.7, 787, 493)]
            self.camera += [
                (self.retry, 640, 358, 1.14), (self.retry+.89, 619, 469, 1.57),
                (self.enter-.3, 638, 469, 1.57), (end+.39, 640, 351, 1.16),
                (self.copy-1.1, 640, 351, 1.16), (self.copy-.12, 719, 444, 1.39)]
        button = target("copy" if self.gif else "done")
        self.path += [(self.copy-(.87 if self.gif else 1.22), 612 if self.gif else 787, 493),
                      (self.copy-.12, *button), (self.copy+.05, *button),
                      (self.copy+.48, button[0]+105, button[1]+23), (self.close, button[0]+105, button[1]+23),
                      (self.paste-.13, 933, 405), (self.outro, 976, 453)]
        self.camera += [(self.close+.3, 640, 360, 1.04), (self.paste+.4, 580, 313, 1.39),
                        (self.outro-1, 583, 313, 1.39), (self.outro, 640, 360, 1)]
        if self.gif:
            # Complete the cursor's motion back to its first frame during the loop.
            self.path.append((self.outro+.47, *self.path[0][1:]))

    def editor(self, p, t, sentence):
        p.drawImage(QRectF(0, 0, 1280, 720), self.mail)
        if self.drag <= t < self.paste:
            size = self.length * ease(t, self.drag, self.select)
            box(p, TEXT_X-1, BASELINE-23, size+2, 31, 2, "#b9d9ff")
        label(p, TEXT_X, BASELINE, sentence, 21)
        if t >= self.paste and (t-self.paste) % 1 < .62:
            x = TEXT_X+self.measure.horizontalAdvance(sentence)+1
            line(p, [(x, BASELINE-22), (x, BASELINE+6)], BLUE)

    def window(self, p, t, palette=False):
        if not self.open <= t < self.close+.32:
            return
        if palette:
            x, y, s = PAL
            pics = self.take["palettes"]
            idx = sum(t >= tick for tick in (self.slash, self.f, self.run-.35))
            pic = pics[idx]
            alpha = ease(t, self.open, self.open+.25)*(1-ease(t, self.run, self.run+.16))
        else:
            x, y, s = PREVIEW
            alpha = ease(t, self.run, self.run+.19)*(1-ease(t, self.close, self.close+.32))
            if t >= self.copy:
                pic = self.take["short_copy" if self.gif else "copied"]
            elif self.diff <= t < self.back:
                pic = self.take["changes"]
            elif self.retry <= t < self.enter:
                pic = self.take["retry"][sum(t >= k for k in self.taps)]
            else:
                second = t >= self.enter
                elapsed = t-(self.enter if second else self.run)
                samples = self.take["second" if second else "first"]
                pic = next((im for dt, im in reversed(samples) if dt <= elapsed), samples[0][1])
        w, h = pic.width()*s/3, pic.height()*s/3
        p.save()
        p.setOpacity(alpha)
        p.translate(x+w/2, y+h/2+12*(1-alpha))
        p.scale(.96+.04*alpha, .96+.04*alpha)
        shadow(p, -w/2, -h/2, w, h, 15, 47)
        p.drawImage(QRectF(-w/2, -h/2, w, h), pic)
        p.restore()

    def title(self, p, age, night):
        p.save()
        u = ease(age, -.25, .68)
        p.translate(640, 360+24*(1-u))
        p.scale(.95+.05*u+.009*age, .95+.05*u+.009*age)
        p.setOpacity(u)
        shadow(p, -54, -128, 108, 108, 27)
        p.drawImage(QRectF(-54, -128, 108, 108), self.logo)
        label(p, 0, 56, "GhostWrite", 66, "white" if night else INK, 700, True)
        p.setOpacity(ease(age, .16, .84))
        label(p, 0, 107, "github.com/Natique1415/GhostWrite" if night else
              "Rewrite selected text offline on Windows", 24,
              "#cddcff" if night else "#445375", 400, True)
        p.restore()

    def frame(self, time, width, height):
        img = canvas(width, height)
        t = time-self.start
        with QPainter(img) as p:
            quality(p)
            p.scale(width/1280, height/720)
            screen = QRectF(0, 0, 1280, 720)
            p.drawImage(screen, self.sky)
            start = 1 if self.gif else ease(t, -.18, .38)
            finish = ease(t, self.outro-.12, self.outro+.48)
            if t < -.10:
                p.save()
                p.translate(0, -36*ease(t, -.49, -.1))
                self.title(p, time+.43, False)
                p.restore()
                p.setOpacity(ease(t, -.49, -.1))
                p.drawImage(screen, self.sky)
                p.setOpacity(1)
            if start and (finish < 1 or self.gif):
                x, y, z = motion(t, self.camera)
                p.save()
                p.translate(640, 360+35*(1-start))
                p.scale(z*start**.04, z*start**.04)
                p.translate(-x, -y)
                blur = ease(t, self.open-.15, self.open+.25)*(1-ease(t, self.close, self.close+.36))
                result = self.take["answer" if self.gif else "result"]
                if blur < 1:
                    self.editor(p, t, result if t >= self.paste else MAIL)
                    if self.gif and finish:
                        p.setOpacity(finish)
                        self.editor(p, 0, MAIL)
                        p.setOpacity(1)
                if blur:
                    p.setOpacity(blur)
                    p.drawImage(screen, self.blur)
                    p.setOpacity(1)
                p.restore()
                if blur:
                    p.fillRect(screen, QColor(27, 43, 83, round(57*blur)))
                p.save()
                p.translate(640, 360)
                p.scale(z, z)
                p.translate(-x, -y)
                if t < self.run+.16:
                    self.window(p, t, palette=True)
                if t >= self.run:
                    self.window(p, t)
                if not self.gif:
                    p.setOpacity(1-finish)
                cursor(p, t, self.path, self.clicks)
                p.restore()
                keys(p, t, ["Ctrl", "Alt", "G"], self.hot, self.open+.12)
                keys(p, t, ["Ctrl", "V"], self.paste-.49, self.paste+.51)
                if start < 1:
                    p.setOpacity(1-start)
                    p.drawImage(screen, self.sky)
                    p.setOpacity(1)
            if finish and not self.gif:
                p.setOpacity(finish)
                p.drawImage(screen, self.night)
                self.title(p, t-self.outro-.12, True)
        return img
