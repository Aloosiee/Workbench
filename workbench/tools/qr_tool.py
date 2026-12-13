from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from ..ui.widgets import SETTINGS, Card, ColorButton, ToolFrame, button, label, repolish


def _esc(s):
    for ch in "\\;,:\"":
        s = s.replace(ch, "\\" + ch)
    return s


def wifi(ssid, password, security, hidden):
    sec = {"WPA/WPA2/WPA3": "WPA", "WEP": "WEP", "None": "nopass"}[security]
    out = f"WIFI:T:{sec};S:{_esc(ssid)};"
    if sec != "nopass":
        out += f"P:{_esc(password)};"
    if hidden:
        out += "H:true;"
    return out + ";"


def vcard(first, last, org, title, phone, email, url, address):
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{last};{first};;;", f"FN:{(first + ' ' + last).strip()}"]
    for key, val in (("ORG", org), ("TITLE", title), ("TEL;TYPE=CELL", phone), ("EMAIL", email), ("URL", url), ("ADR;TYPE=HOME", f";;{address};;;;" if address else "")):
        if val:
            lines.append(f"{key}:{val}")
    lines.append("END:VCARD")
    return "\n".join(lines)


def email(to, subject, body):
    q = "&".join(f"{k}={quote(v)}" for k, v in (("subject", subject), ("body", body)) if v)
    return f"mailto:{to}" + (f"?{q}" if q else "")


class QrPage(ToolFrame):
    KINDS = ["Link or text", "Wi-Fi", "Contact card", "Email", "Phone call", "SMS", "Location"]

    def __init__(self, tool):
        super().__init__(tool)
        self.timer = QTimer(self, singleShot=True, interval=60)
        self.timer.timeout.connect(self.render)
        row = QHBoxLayout()
        row.setSpacing(16)
        holder = QWidget()
        holder.setObjectName("PageBody")
        cards = QVBoxLayout(holder)
        cards.setContentsMargins(0, 0, 8, 0)
        cards.setSpacing(4)
        content = Card("QR", "Content")
        self.kind = QComboBox()
        self.kind.addItems(self.KINDS)
        self.kind.setMinimumWidth(170)
        content.add_right(self.kind)
        lv = content.body(margins=(16, 0, 16, 16), spacing=10)
        self.forms = QStackedWidget()
        self.fields = {}
        self._build_forms()
        lv.addWidget(self.forms)
        self.kind.currentIndexChanged.connect(self._kind)
        self._kind(0)
        cards.addWidget(content)
        style_card = Card("options", "Style")
        style = QFormLayout()
        style.setVerticalSpacing(8)
        self.ec = QComboBox()
        for t, v in (("Low (7%)", "L"), ("Medium (15%)", "M"), ("Quartile (25%)", "Q"), ("High (30%)", "H")):
            self.ec.addItem(t, v)
        self.ec.setCurrentIndex(1)
        self.size = QSpinBox()
        self.size.setRange(1, 64)
        self.size.setValue(12)
        self.size.setSuffix(" px per module")
        self.border = QSpinBox()
        self.border.setRange(0, 16)
        self.border.setValue(4)
        self.border.setSuffix(" modules")
        self.dark = ColorButton("#111111")
        self.light = ColorButton("#ffffff")
        style.addRow("Error correction", self.ec)
        style.addRow("Size", self.size)
        style.addRow("Quiet zone", self.border)
        style.addRow("Foreground", self.dark)
        style.addRow("Background", self.light)
        style_card.body(margins=(16, 0, 16, 16)).addLayout(style)
        cards.addWidget(style_card)
        cards.addStretch(1)
        left = QScrollArea()
        left.setObjectName("PageScroll")
        left.setWidgetResizable(True)
        left.setFrameShape(QFrame.NoFrame)
        left.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left.setFixedWidth(440)
        left.setWidget(holder)
        row.addWidget(left)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        right = QVBoxLayout(preview_card)
        right.setContentsMargins(16, 16, 16, 16)
        right.setSpacing(10)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(320, 320)
        right.addWidget(self.preview, 1)
        self.info = label("", "muted")
        self.info.setAlignment(Qt.AlignCenter)
        right.addWidget(self.info)
        btns = QHBoxLayout()
        btns.addStretch()
        self.copy_btn = button("Copy image")
        self.svg_btn = button("Save SVG")
        self.png_btn = button("Save PNG", primary=True)
        self.copy_btn.clicked.connect(self._copy)
        self.svg_btn.clicked.connect(lambda: self._save("svg"))
        self.png_btn.clicked.connect(lambda: self._save("png"))
        for b in (self.copy_btn, self.svg_btn, self.png_btn):
            btns.addWidget(b)
        btns.addStretch()
        right.addLayout(btns)
        row.addWidget(preview_card, 1)
        self.body.addLayout(row, 1)

        for w in (self.ec, self.size, self.border):
            (w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged).connect(self.schedule)
        self.dark.changed.connect(self.schedule)
        self.light.changed.connect(self.schedule)
        self.png = None
        self.render()

    def _field(self, form, key, label_text, kind="line", placeholder="", choices=None):
        if kind == "text":
            w = QPlainTextEdit()
            w.setPlaceholderText(placeholder)
            w.setFixedHeight(90)
            w.textChanged.connect(self.schedule)
            get = w.toPlainText
        elif kind == "check":
            w = QCheckBox(label_text)
            w.toggled.connect(self.schedule)
            get = w.isChecked
            label_text = ""
        elif kind == "choice":
            w = QComboBox()
            w.addItems(choices)
            w.currentIndexChanged.connect(self.schedule)
            get = w.currentText
        else:
            w = QLineEdit()
            w.setPlaceholderText(placeholder)
            w.textChanged.connect(self.schedule)
            get = w.text
        form.addRow(label_text, w)
        self.fields[key] = get
        return w

    def _build_forms(self):
        def page():
            w = QWidget()
            f = QFormLayout(w)
            f.setContentsMargins(0, 0, 0, 0)
            f.setVerticalSpacing(8)
            self.forms.addWidget(w)
            return f

        f = page()
        t = self._field(f, "text", "", "text", "https://example.com or any text")
        t.setPlainText("https://example.com")
        f = page()
        self._field(f, "ssid", "Network name")
        self._field(f, "wpass", "Password")
        self._field(f, "wsec", "Security", "choice", choices=["WPA/WPA2/WPA3", "WEP", "None"])
        self._field(f, "whidden", "Hidden network", "check")
        f = page()
        for k, l in (("first", "First name"), ("last", "Last name"), ("org", "Company"), ("title", "Job title"), ("phone", "Phone"), ("vemail", "Email"), ("url", "Website"), ("addr", "Address")):
            self._field(f, k, l)
        f = page()
        self._field(f, "to", "To", placeholder="name@example.com")
        self._field(f, "subject", "Subject")
        self._field(f, "ebody", "Message", "text")
        f = page()
        self._field(f, "tel", "Phone number", placeholder="+1 514 555 0100")
        f = page()
        self._field(f, "smsto", "Phone number")
        self._field(f, "sms", "Message", "text")
        f = page()
        self._field(f, "lat", "Latitude", placeholder="45.4972")
        self._field(f, "lon", "Longitude", placeholder="-73.5790")

    def _kind(self, i):
        from PySide6.QtWidgets import QSizePolicy

        for j in range(self.forms.count()):
            pol = QSizePolicy.Preferred if j == i else QSizePolicy.Ignored
            self.forms.widget(j).setSizePolicy(pol, pol)
        self.forms.setCurrentIndex(i)
        self.forms.adjustSize()
        self.schedule()

    def schedule(self, *_):
        self.timer.start()

    def payload(self):
        g = {k: f() for k, f in self.fields.items()}
        k = self.kind.currentText()
        if k == "Link or text":
            return g["text"]
        if k == "Wi-Fi":
            return wifi(g["ssid"], g["wpass"], g["wsec"], g["whidden"]) if g["ssid"] else ""
        if k == "Contact card":
            return vcard(g["first"], g["last"], g["org"], g["title"], g["phone"], g["vemail"], g["url"], g["addr"]) if (g["first"] or g["last"] or g["org"]) else ""
        if k == "Email":
            return email(g["to"], g["subject"], g["ebody"]) if g["to"] else ""
        if k == "Phone call":
            return f"tel:{g['tel'].replace(' ', '')}" if g["tel"] else ""
        if k == "SMS":
            return f"SMSTO:{g['smsto'].replace(' ', '')}:{g['sms']}" if g["smsto"] else ""
        if k == "Location":
            return f"geo:{g['lat'].strip()},{g['lon'].strip()}" if g["lat"] and g["lon"] else ""
        return ""

    def _opts(self):
        return dict(ec=self.ec.currentData(), border=self.border.value(), dark=self.dark.value(), light=self.light.value())

    def render(self):
        import wb_core

        data = self.payload()
        on = bool(data)
        for b in (self.copy_btn, self.svg_btn, self.png_btn):
            b.setEnabled(on)
        if not on:
            self.png = None
            self.preview.clear()
            self.preview.setText("Fill in the fields to generate a code")
            self.info.setText("")
            return
        try:
            self.png = wb_core.qr_png(data, scale=self.size.value(), **self._opts())
            n, _ = wb_core.qr_matrix(data, self.ec.currentData())
        except ValueError as e:
            self.png = None
            self.preview.setText(str(e))
            self.info.setText("Too much data for a QR code at this error correction level.")
            self.info.setProperty("role", "error")
            repolish(self.info)
            return
        img = QImage.fromData(self.png, "PNG")
        side = img.width()
        dpr = self.devicePixelRatioF()
        target = int(min(360, max(200, side)) * dpr)
        pm = QPixmap.fromImage(img).scaled(target, target, Qt.KeepAspectRatio, Qt.FastTransformation)
        pm.setDevicePixelRatio(dpr)
        self.preview.setPixmap(pm)
        self.info.setProperty("role", "muted")
        repolish(self.info)
        self.info.setText(f"{side} × {side} px  ·  {n}×{n} modules  ·  {len(data.encode())} bytes")

    def _copy(self):
        if self.png:
            QGuiApplication.clipboard().setImage(QImage.fromData(self.png, "PNG"))
            self.info.setText("Copied to clipboard")

    def _save(self, ext):
        import wb_core

        data = self.payload()
        if not data:
            return
        start = Path(SETTINGS.value("last_save_dir", str(Path.home()))) / f"qr.{ext}"
        dest, _ = QFileDialog.getSaveFileName(self, "Save QR code", str(start), f"{ext.upper()} (*.{ext})")
        if not dest:
            return
        SETTINGS.setValue("last_save_dir", str(Path(dest).parent))
        if ext == "svg":
            Path(dest).write_text(wb_core.qr_svg(data, **self._opts()), encoding="utf-8")
        else:
            Path(dest).write_bytes(self.png)
        self.info.setText(f"Saved {Path(dest).name}")
