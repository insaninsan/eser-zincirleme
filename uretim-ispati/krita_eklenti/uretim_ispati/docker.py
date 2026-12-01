"""Krita paneli (docker): düğmeler, zamanlayıcı ve durum. İş mantığı kontrol.py'de.

Bu katman Krita olmadan çalıştırılamadığı için bilerek ince tutuldu:
  - belgenin birleşik görüntüsünü (projection) GUI iş parçacığında alır,
  - PNG'ye çevirmeyi (encode_png) arka plan işçisine bırakır,
  - durumu yarım saniyede bir denetleyiciden okuyup gösterir.
Not: Krita'nın Python arayüzü fırça vuruşlarını bildirmiyor; bu yüzden "her 20 vuruşta"
yerine sadece "her 30 saniyede, görüntü değiştiyse" adım alınır ("Şimdi adım al" da var).
"""
from pathlib import Path

from krita import DockWidget, Krita

try:  # Krita 5.x: Qt5
    from PyQt5.QtCore import QBuffer, QIODevice, QTimer
    from PyQt5.QtWidgets import (QFileDialog, QFormLayout, QLabel, QLineEdit, QMessageBox,
                                 QPushButton, QScrollArea, QVBoxLayout, QWidget)
except ImportError:  # Krita 6: Qt6
    from PyQt6.QtCore import QBuffer, QIODevice, QTimer
    from PyQt6.QtWidgets import (QFileDialog, QFormLayout, QLabel, QLineEdit, QMessageBox,
                                 QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .kayit import DEFAULT_KEY, DEFAULT_NODE
from .kontrol import STEP_SECONDS, Controller

_WRITE_ONLY = getattr(QIODevice, "WriteOnly", None) or QIODevice.OpenModeFlag.WriteOnly


def encode_png(image):
    """QImage -> PNG baytları. Arka plan işçisinde çalışır (QImage okumak iş parçacığı güvenli)."""
    buf = QBuffer()
    buf.open(_WRITE_ONLY)
    if not image.save(buf, "PNG"):
        raise RuntimeError("görüntü PNG'ye çevrilemedi")
    return bytes(buf.data())


class UretimIspatiDocker(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Üretim İspatı")
        self.controller = Controller(encode=encode_png)
        self.document = None  # kaydı yapılan belge (başlatınca sabitlenir)

        root = QWidget()
        layout = QVBoxLayout(root)
        form = QFormLayout()
        self.node_edit = QLineEdit(DEFAULT_NODE)
        form.addRow("Düğüm", self.node_edit)
        self.work_label, self.steps_label = QLabel("–"), QLabel("0")
        self.block_label, self.creator_label = QLabel("–"), QLabel("–")
        form.addRow("Eser", self.work_label)
        form.addRow("Adım", self.steps_label)
        form.addRow("Son blok", self.block_label)
        form.addRow("Üretici", self.creator_label)
        layout.addLayout(form)

        self.start_btn = QPushButton("Kaydı başlat")
        self.step_btn = QPushButton("Şimdi adım al")
        self.finish_btn = QPushButton("Bitir ve PNG kaydet…")
        self.package_btn = QPushButton("Süreç paketini kaydet…")
        for btn, slot in [(self.start_btn, self.start), (self.step_btn, self.step_now),
                          (self.finish_btn, self.finish), (self.package_btn, self.save_package)]:
            btn.clicked.connect(slot)
            layout.addWidget(btn)
        self.status_label = QLabel(self.controller.status)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        hint = QLabel("Görüntü hiçbir yere gönderilmez: düğüme sadece parmak izi (SHA-256), "
                      "imza ve zaman gider. Mühür için algısal hash düğümde hesaplanır, saklanmaz.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        # Panel alanı kısa olunca içerik sıkışıp üst satır kırpılıyordu (Krita'da görüldü):
        # kaydırma alanı içinde içerik kendi boyunu korur, gerekirse kaydırılır
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(root)
        self.setWidget(scroll)

        self.step_timer = QTimer(self)
        self.step_timer.timeout.connect(self.step_now)
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.refresh)
        self.ui_timer.start(500)
        self.refresh()

    def canvasChanged(self, canvas):  # DockWidget'ın zorunlu metodu; belge değişimi bizi etkilemez
        pass

    # ---------- görüntü ----------

    def grab(self):
        """Kaydı yapılan belgenin o anki birleşik hâli (QImage). Belge kapandıysa None."""
        doc = self.document
        if doc is None:
            return None
        try:
            return doc.projection(0, 0, doc.width(), doc.height())
        except Exception:
            return None

    # ---------- eylemler ----------

    def start(self):
        doc = Krita.instance().activeDocument()
        if doc is None:
            QMessageBox.information(self, "Üretim İspatı", "Önce bir belge açın ya da oluşturun.")
            return
        self.document = doc
        self.controller.start(self.grab(), self.node_edit.text().strip() or DEFAULT_NODE, DEFAULT_KEY)
        self.step_timer.start(STEP_SECONDS * 1000)

    def step_now(self):
        image = self.grab()
        if image is None:
            self.step_timer.stop()
            self.controller.status, self.controller.ok = "Belge kapatıldı: kayıt durdu.", False
            return
        self.controller.step(image)

    def finish(self):
        image = self.grab()
        if image is None:
            return
        default = str(Path.home() / f"eser-{self.controller.recorder.work_id[:8]}.png")
        path, _ = QFileDialog.getSaveFileName(self, "Bitmiş eseri kaydet", default, "PNG (*.png)")
        if not path:
            return
        self.step_timer.stop()
        self.controller.finish(image, path)

    def save_package(self):
        default = str(Path.home() / f"surec-{self.controller.recorder.work_id[:8]}.zip")
        path, _ = QFileDialog.getSaveFileName(self, "Süreç paketini kaydet", default, "Zip (*.zip)")
        if path:
            self.controller.save_package(path)

    # ---------- görüntüleme ----------

    def refresh(self):
        c = self.controller
        s = c.summary()
        self.work_label.setText(s["work"])
        self.steps_label.setText(str(s["steps"]))
        self.block_label.setText(s["block"])
        self.creator_label.setText(s["creator"])
        self.status_label.setText(c.status)
        self.status_label.setStyleSheet("" if c.ok else "color: #c0392b;")
        self.start_btn.setEnabled(not c.recording)
        self.node_edit.setEnabled(not c.recording)
        self.step_btn.setEnabled(c.recording)
        self.finish_btn.setEnabled(c.recording and s["steps"] > 0)
        self.package_btn.setEnabled(c.recorder is not None and s["steps"] > 0)
