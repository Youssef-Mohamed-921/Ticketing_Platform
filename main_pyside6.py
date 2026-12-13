import csv
import math
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QDateTime, QUrl
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont, QPalette
from PySide6.QtWidgets import (
    QTabWidget,
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QComboBox, QMessageBox,
    QStackedWidget, QGraphicsDropShadowEffect, QTableWidget,
    QTableWidgetItem, QHeaderView, QLineEdit, QDialog, QFormLayout,
    QSpinBox, QDoubleSpinBox, QDateTimeEdit, QDialogButtonBox,
    QAbstractItemView, QProgressBar, QFileDialog, QListView
)


try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    HAS_WEBENGINE = True
except ImportError:
    QWebEngineView = None
    HAS_WEBENGINE = False

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    import plotly  # noqa: F401
    from venue_3d import build_3d_venue_figure
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

from database.database_manager import (
    DB_PATH,
    get_event_report, get_events, add_event as db_add_event, update_event, delete_event,
    get_tickets, get_ticket_details, get_ticket_by_code, add_attendee,
    add_ticket, cancel_ticket, check_in_ticket
)


APP_STYLE = """
* { font-family: 'Segoe UI'; }
QMainWindow, QWidget#Root {
    background: qradialgradient(cx:0.15, cy:0.1, radius:1.1, stop:0 #111c33, stop:1 #080d1a);
    color: #e8eefb;
}

/* 3D Elevated Sidebar */
QFrame#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14223b, stop:1 #0d1628);
    border-top: 1px solid #2b4266;
    border-left: 1px solid #243958;
    border-right: 1px solid #131f34;
    border-bottom: 2px solid #09101d;
    border-radius: 22px;
}

QLabel#Brand { color: #f4f7ff; font-size: 22px; font-weight: 800; letter-spacing: 1px; }
QLabel#BrandAccent { color: #36d6c5; font-size: 22px; font-weight: 800; }
QLabel#Muted { color: #8292ad; font-size: 12px; }
QLabel#PageTitle { color: #f4f7ff; font-size: 29px; font-weight: 800; }
QLabel#Subtitle { color: #8292ad; font-size: 13px; }
QLabel#SectionTitle { color: #edf3ff; font-size: 16px; font-weight: 750; }
QLabel#BigRevenue { color: #50e1d0; font-size: 31px; font-weight: 850; }

/* Navigation Buttons */
QPushButton#NavButton {
    text-align: left;
    color: #9eacc4;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 13px 15px;
    font-size: 13px;
    font-weight: 650;
}
QPushButton#NavButton:hover {
    color: #ffffff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1c2e4a, stop:1 #16243b);
    border-top: 1px solid #2c456b;
}
QPushButton#NavButton[active="true"] {
    color: #ffffff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #19566d, stop:1 #163753);
    border-top: 1px solid #3bd9c8;
    border-left: 1px solid #2b7a8a;
    border-right: 1px solid #14364d;
    border-bottom: 2px solid #0e2638;
}

/* 3D Elevated Panels & Metric Cards */
QFrame#Panel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #15243c, stop:1 #0f1a2d);
    border-top: 1px solid #2b4266;
    border-left: 1px solid #233754;
    border-right: 1px solid #142136;
    border-bottom: 2px solid #0a111f;
    border-radius: 19px;
}

QFrame#MetricCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1d314f, stop:1 #101c30);
    border-top: 1px solid #354f75;
    border-left: 1px solid #2b4366;
    border-right: 1px solid #152238;
    border-bottom: 3px solid #0a1220;
    border-radius: 18px;
}
QFrame#MetricCard[accent="teal"] { border-top: 3px solid #36d6c5; }
QFrame#MetricCard[accent="blue"] { border-top: 3px solid #5798ff; }
QFrame#MetricCard[accent="violet"] { border-top: 3px solid #a78bfa; }
QFrame#MetricCard[accent="orange"] { border-top: 3px solid #fbad60; }

QLabel#MetricLabel { color: #91a1bb; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; }
QLabel#MetricValue { color: #f5f8ff; font-size: 27px; font-weight: 800; }
QLabel#MetricHint { color: #71839f; font-size: 11px; }

/* Upgraded 3D Event ComboBox */
QComboBox {
    color: #f0f7ff;
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #1d314f,
        stop:1 #111d31
    );
    border-top: 1px solid #416188;
    border-left: 1px solid #36516f;
    border-right: 1px solid #22354d;
    border-bottom: 2px solid #0d1626;
    border-radius: 13px;
    padding: 10px 16px;
    min-width: 280px;
    min-height: 26px;
    font-size: 13px;
    font-weight: 700;
    selection-background-color: #176b73;
}
QComboBox:hover {
    border: 1px solid #36d6c5;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #223b5e, stop:1 #16263f);
}
QComboBox:focus {
    border: 1px solid #50e1d0;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 42px;
    border-left: 1px solid #304762;
    border-top-right-radius: 13px;
    border-bottom-right-radius: 13px;
}
QComboBox::down-arrow {
    width: 10px;
    height: 10px;
}
QComboBox QAbstractItemView {
    background-color: #0f1a2d;
    color: #eaf1ff;
    border: 1px solid #36516f;
    outline: none;
    padding: 4px;
    selection-background-color: #176b73;
    selection-color: #ffffff;
}
QComboBox QAbstractItemView,
QComboBox QListView {
    background-color: #0b1324;
    color: #eaf1ff;
    border: 1px solid #263b59;
    border-radius: 10px;
    outline: none;
    padding: 4px;
    selection-background-color: #176b73;
    selection-color: #ffffff;
}
QComboBox QAbstractItemView::item,
QComboBox QListView::item {
    background-color: transparent;
    padding: 8px 12px;
    border-radius: 6px;
}
QComboBox QAbstractItemView::item:hover,
QComboBox QListView::item:hover,
QComboBox QAbstractItemView::item:selected,
QComboBox QListView::item:selected {
    background-color: #176b73;
    color: #ffffff;
}
QComboBox QAbstractItemView::item:hover {
    background-color: #203d56;
    color: #50e1d0;
}

/* 3D Buttons */
QPushButton#PrimaryButton {
    color: #06151b;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #62f0df, stop:1 #22aebc);
    border-top: 1px solid #96fff3;
    border-bottom: 2px solid #137682;
    border-radius: 11px;
    padding: 11px 18px;
    font-weight: 800;
}
QPushButton#PrimaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #7cf7e8, stop:1 #2bc2d1);
}
QPushButton#PrimaryButton:pressed {
    background: #1d96a3;
    border-top: 2px solid #137682;
    border-bottom: 1px solid #62f0df;
}

QPushButton#SecondaryButton {
    color: #dce8fa;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #223554, stop:1 #16243a);
    border-top: 1px solid #3a547d;
    border-left: 1px solid #2d4366;
    border-right: 1px solid #18273f;
    border-bottom: 2px solid #0c1524;
    border-radius: 11px;
    padding: 11px 17px;
    font-weight: 700;
}
QPushButton#SecondaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2b4269, stop:1 #1c2e4a);
    border-top: 1px solid #4a6b9e;
}

QLabel#Pill {
    color: #6ee7d8;
    background: #123c43;
    border: 1px solid #1b5d63;
    border-radius: 9px;
    padding: 5px 10px;
    font-size: 10px;
    font-weight: 800;
}

/* Inputs */
QLineEdit, QSpinBox, QDoubleSpinBox, QDateTimeEdit {
    color: #edf4ff;
    background: #0d1728;
    border: 1px solid #2a3d5b;
    border-bottom: 1px solid #3a5278;
    border-radius: 10px;
    padding: 10px 12px;
    selection-background-color: #176b73;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateTimeEdit:focus {
    border: 1px solid #50e1d0;
    background: #101d33;
}

/* Tables */
QTableWidget {
    background: #101b2e;
    alternate-background-color: #15233a;
    color: #e8eefb;
    border: 1px solid #263a57;
    border-radius: 14px;
    gridline-color: #22334c;
    selection-background-color: #174d62;
    selection-color: #ffffff;
    padding: 6px;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #203452, stop:1 #17263d);
    color: #a9bcd8;
    border: 0;
    border-bottom: 1px solid #304563;
    padding: 12px 8px;
    font-weight: 800;
}
QTableWidget::item { padding: 9px 6px; }

/* Progress Bars */
QProgressBar {
    background: #0c1524;
    border: 1px solid #253856;
    border-radius: 7px;
    text-align: center;
    color: #e8eefb;
    font-size: 11px;
    font-weight: 700;
    min-height: 16px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22aebc, stop:1 #50e1d0);
    border-radius: 6px;
}

QDialog { background: #101a2d; color: #e8eefb; }
QDialog QLabel { color: #c8d5e8; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 18px;
    background: #203651;
    border: 0;
}
"""

def style_combobox_popup(combo):
    view = QListView()
    view.setSpacing(6)  # ده بيدي مسافة فعلية بين كل عنصر والتاني
    combo.setView(view)
    view.setStyleSheet("""
        QListView {
            background-color: #0b1324;
            color: #eaf1ff;
            border: 1px solid #263b59;
            border-radius: 10px;
            outline: none;
            padding: 6px;
        }
        QListView::item {
            background-color: transparent;
            padding: 8px 12px;
            min-height: 22px;  /* يضمن إن كل صف ياخد ارتفاع مريح */
            border-radius: 6px;
        }
        QListView::item:hover, QListView::item:selected {
            background-color: #176b73;
            color: #ffffff;
        }
    """)
    container = view.parentWidget()
    if container is not None:
        # شيلنا الـ border من هنا عشان مايبقاش فيه إطارين جوه بعض
        container.setStyleSheet("background-color: #0b1324; border: none;")

def add_shadow(widget, blur=28, y=9, alpha=140):
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)




class Native3DVenueCanvas(QWidget):
    """Zero-dependency native PySide6 3D-perspective rotatable seating hall fallback."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(340)
        self.report = None
        self.yaw = 0.45
        self.pitch = 0.55
        self._last_pos = None
        self.setCursor(Qt.OpenHandCursor)

    def set_report(self, report):
        self.report = report
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._last_pos = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._last_pos is not None:
            delta = event.position() - self._last_pos
            self.yaw += delta.x() * 0.008
            self.pitch = max(0.15, min(1.35, self.pitch + delta.y() * 0.006))
            self._last_pos = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self._last_pos = None
        self.setCursor(Qt.OpenHandCursor)

    def _project(self, x, y, z, cx, cy, scale):
        cy_a, sy_a = math.cos(self.yaw), math.sin(self.yaw)
        cp_a, sp_a = math.cos(self.pitch), math.sin(self.pitch)
        rx = x * cy_a - y * sy_a
        ry = x * sy_a + y * cy_a
        ry2 = ry * cp_a - z * sp_a
        rz2 = ry * sp_a + z * cp_a
        dist = 32.0
        factor = dist / max(6.0, dist + ry2)
        return cx + rx * scale * factor, cy - rz2 * scale * factor, ry2

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0f1a2d"))

        if not self.report:
            painter.setPen(QColor("#8292ad"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Select an event to preview the 3D Venue Hall")
            return

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h * 0.56
        scale = min(w, h) / 24.0

        # Draw stage
        stage_pts = [self._project(x, y, 0.4, cx, cy, scale) for x, y in [(-7, -3.5), (7, -3.5), (7, 0.2), (-7, 0.2)]]
        painter.setPen(QPen(QColor("#50e1d0"), 2))
        painter.setBrush(QBrush(QColor("#1b3559")))
        from PySide6.QtGui import QPolygonF
        from PySide6.QtCore import QPointF
        painter.drawPolygon(QPolygonF([QPointF(px, py) for px, py, _ in stage_pts]))
        sx, sy, _ = self._project(0, -1.6, 0.8, cx, cy, scale)
        painter.setFont(QFont("Segoe UI", 10, QFont.Bold))
        painter.drawText(int(sx - 42), int(sy), "MAIN STAGE")

        total_cap = max(1, int(self.report["capacity"]))
        vip_cap = max(0, int(self.report["vip_capacity"]))
        gen_cap = max(0, total_cap - vip_cap)
        vip_sold = self.report["ticket_types"].get("VIP", {}).get("active_tickets", 0)
        gen_sold = self.report["ticket_types"].get("GENERAL", {}).get("active_tickets", 0)

        ratio = min(1.0, 260 / total_cap)
        vis_vip = max(1 if vip_cap > 0 else 0, round(vip_cap * ratio))
        vis_gen = max(1 if gen_cap > 0 else 0, round(gen_cap * ratio))
        vis_vip_sold = round((vip_sold / vip_cap) * vis_vip) if vip_cap else 0
        vis_gen_sold = round((gen_sold / gen_cap) * vis_gen) if gen_cap else 0

        seats = []
        spr = max(8, min(18, int(math.sqrt(vis_vip + vis_gen)) + 2))
        vip_rows = math.ceil(vis_vip / spr) if vis_vip else 0

        for idx in range(vis_vip):
            r, c = idx // spr, idx % spr
            rc = min(spr, vis_vip - r * spr)
            aisle = 0.7 if c >= rc / 2 else -0.7
            x = (c - (rc - 1) / 2.0) * 1.0 + aisle
            y = (2 + r) * 1.25 + 0.03 * (x ** 2)
            z = 0.5 + r * 0.45
            px, py, depth = self._project(x, y, z, cx, cy, scale)
            color = QColor("#a78bfa") if idx < vis_vip_sold else QColor("#f59e0b")
            seats.append((depth, px, py, 5.5, color))

        for idx in range(vis_gen):
            r, c = idx // spr, idx % spr
            rc = min(spr, vis_gen - r * spr)
            aisle = 0.7 if c >= rc / 2 else -0.7
            x = (c - (rc - 1) / 2.0) * 1.0 + aisle
            y = (3 + vip_rows + r) * 1.25 + 0.03 * (x ** 2)
            z = 0.5 + (vip_rows + r) * 0.45
            px, py, depth = self._project(x, y, z, cx, cy, scale)
            color = QColor("#3b82f6") if idx < vis_gen_sold else QColor("#36d6c5")
            seats.append((depth, px, py, 4.2, color))

        for _, px, py, rad, color in sorted(seats, key=lambda s: s[0], reverse=True):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawEllipse(QPointF(px, py), rad, rad)

        painter.setPen(QColor("#8292ad"))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(14, h - 12, "Drag with mouse to rotate 3D Hall  •  Gold: VIP Avail | Purple: VIP Booked | Teal: Gen Avail | Blue: Gen Booked")


class Venue3DWidget(QWidget):
    """Embeds interactive Plotly 3D Hall via QWebEngineView (loaded from local file), with Native3DVenueCanvas fallback."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.last_report = None
        self._last_sig = 'UNSET'
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.stack = QStackedWidget()
        self.native = Native3DVenueCanvas()
        self.stack.addWidget(self.native)

        if HAS_WEBENGINE and HAS_PLOTLY:
            self.web = QWebEngineView()
            self.web.setMinimumHeight(340)
            self.web.page().setBackgroundColor(QColor("#0f1a2d"))
            self.stack.addWidget(self.web)
            self.stack.setCurrentWidget(self.web)
            self.use_web = True
        else:
            self.web = None
            self.stack.setCurrentWidget(self.native)
            self.use_web = False

        layout.addWidget(self.stack, 1)

        if self.web is not None:
            bar = QHBoxLayout()
            bar.addStretch()
            self.mode_btn = QPushButton("Switch to Native 3D")
            self.mode_btn.setObjectName("SecondaryButton")
            self.mode_btn.setStyleSheet("padding: 5px 12px; font-size: 11px;")
            self.mode_btn.setCursor(Qt.PointingHandCursor)
            self.mode_btn.clicked.connect(self.toggle_mode)
            bar.addWidget(self.mode_btn)
            layout.addLayout(bar)

    def toggle_mode(self, *_):
        if self.web is None:
            return
        self.use_web = not self.use_web
        if self.use_web:
            self.stack.setCurrentWidget(self.web)
            self.mode_btn.setText("Switch to Native 3D")
        else:
            self.stack.setCurrentWidget(self.native)
            self.mode_btn.setText("Switch to Plotly 3D")
        self.update_venue(self.last_report, force=True)

    def _report_signature(self, report):
        if not report:
            return None
        vip_sold = report["ticket_types"].get("VIP", {}).get("active_tickets", 0)
        gen_sold = report["ticket_types"].get("GENERAL", {}).get("active_tickets", 0)
        return (
            report["event_id"],
            report["title"],
            report["capacity"],
            report["vip_capacity"],
            vip_sold,
            gen_sold,
        )

    def update_venue(self, report, force=False):
        self.last_report = report
        sig = self._report_signature(report)
        if not force and sig == self._last_sig:
            return
        self._last_sig = sig
        self.native.set_report(report)
        if self.web is not None and self.use_web:
            fig = build_3d_venue_figure(report)
            html = fig.to_html(include_plotlyjs="cdn", full_html=True).replace(
                "<head>",
                "<head><style>html,body{overflow:hidden;margin:0;background:#0f1a2d;}</style>",
                1,
            )
            self.web.setHtml(html)


class MetricCard(QFrame):
    def __init__(self, label, value, hint, accent):
        super().__init__()
        self.setObjectName("MetricCard")
        self.setProperty("accent", accent)
        self.setMinimumHeight(142)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(19, 17, 19, 16)
        layout.setSpacing(7)
        self.label = QLabel(label.upper())
        self.label.setObjectName("MetricLabel")
        self.value = QLabel(value)
        self.value.setObjectName("MetricValue")
        self.hint = QLabel(hint)
        self.hint.setObjectName("MetricHint")
        layout.addWidget(self.label)
        layout.addSpacing(5)
        layout.addWidget(self.value)
        layout.addStretch()
        layout.addWidget(self.hint)
        add_shadow(self, blur=26, y=8, alpha=150)

    def set_value(self, value):
        self.value.setText(str(value))


class DashboardPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        self.event_ids = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 25)
        root.setSpacing(20)

        top = QHBoxLayout()
        heading = QVBoxLayout()
        eyebrow = QLabel("OVERVIEW  /  CONTROL CENTER")
        eyebrow.setObjectName("Muted")
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel("A live snapshot of your event operations and ticket sales.")
        subtitle.setObjectName("Subtitle")
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(subtitle)
        top.addLayout(heading)
        top.addStretch()

        self.event_combo = QComboBox()
        style_combobox_popup(self.event_combo)
        self.event_combo.setMinimumWidth(300)
        self.event_combo.setMinimumHeight(48)
        self.event_combo.setCursor(Qt.PointingHandCursor)
        self.event_combo.currentIndexChanged.connect(self.on_event_changed)
        add_shadow(self.event_combo, blur=18, y=5, alpha=120)
        top.addWidget(self.event_combo, alignment=Qt.AlignVCenter)

        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_all)
        top.addWidget(refresh, alignment=Qt.AlignVCenter)
        root.addLayout(top)

        self.cards = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(15)
        grid.setVerticalSpacing(15)
        specs = [
            ("active", "Active Tickets", "0", "Valid + checked-in tickets", "teal", 0, 0),
            ("revenue", "Total Revenue", "$0.00", "Recorded ticket sales", "blue", 0, 1),
            ("used", "Checked In", "0", "Tickets already scanned", "violet", 0, 2),
            ("remaining", "Tickets Available", "0", "Remaining event capacity", "orange", 0, 3),
        ]
        for key, label, value, hint, accent, row, col in specs:
            card = MetricCard(label, value, hint, accent)
            self.cards[key] = card
            grid.addWidget(card, row, col)
        root.addLayout(grid)

        lower = QHBoxLayout()
        lower.setSpacing(16)

        overview = QFrame()
        overview.setObjectName("Panel")
        overview_outer = QVBoxLayout(overview)
        overview_outer.setContentsMargins(16, 14, 16, 14)
        overview_tabs = QTabWidget()
        overview_tabs.setStyleSheet(
            "QTabWidget::pane { border: 0; background: transparent; }"
            "QTabBar::tab { background: #15243d; color: #9eacc4; padding: 8px 16px; border-radius: 8px; margin-right: 6px; font-weight: 700; }"
            "QTabBar::tab:selected { background: #19566d; color: #ffffff; border: 1px solid #36d6c5; }"
        )

        self.venue_3d = Venue3DWidget()
        overview_tabs.addTab(self.venue_3d, "3D Venue Hall")

        perf_tab = QWidget()
        overview_layout = QVBoxLayout(perf_tab)
        overview_layout.setContentsMargins(6, 10, 6, 6)
        overview_layout.setSpacing(12)

        overview_header = QHBoxLayout()
        section = QLabel("Event performance")
        section.setObjectName("SectionTitle")
        self.status_pill = QLabel("LIVE OVERVIEW")
        self.status_pill.setObjectName("Pill")
        overview_header.addWidget(section)
        overview_header.addStretch()
        overview_header.addWidget(self.status_pill)
        overview_layout.addLayout(overview_header)

        self.event_name = QLabel("Select an event to view its performance")
        self.event_name.setStyleSheet("font-size:20px;font-weight:800;color:#f3f7ff;")
        self.event_meta = QLabel("Event details will appear here.")
        self.event_meta.setObjectName("Subtitle")
        overview_layout.addWidget(self.event_name)
        overview_layout.addWidget(self.event_meta)
        overview_layout.addSpacing(4)

        self.general_value = QLabel("GENERAL   —   0 active")
        self.general_bar = QProgressBar()
        self.general_bar.setFormat("%p% filled")
        self.vip_value = QLabel("VIP             —   0 active")
        self.vip_bar = QProgressBar()
        self.vip_bar.setFormat("%p% filled")

        for label, bar in ((self.general_value, self.general_bar), (self.vip_value, self.vip_bar)):
            box = QFrame()
            box.setStyleSheet("background:#15243d;border:1px solid #293d5b;border-radius:12px;")
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(14, 12, 14, 12)
            box_layout.setSpacing(8)
            label.setStyleSheet("color:#d6e2f5;font-size:13px;font-weight:700;border:0;background:transparent;")
            box_layout.addWidget(label)
            box_layout.addWidget(bar)
            overview_layout.addWidget(box)

        overview_layout.addStretch()
        overview_tabs.addTab(perf_tab, "Capacity Breakdown")
        overview_outer.addWidget(overview_tabs)
        lower.addWidget(overview, 3)

        actions = QFrame()
        actions.setObjectName("Panel")
        add_shadow(actions, blur=28, y=9, alpha=145)
        actions_layout = QVBoxLayout(actions)
        actions_layout.setContentsMargins(21, 20, 21, 20)
        actions_layout.setSpacing(11)
        actions_title = QLabel("Quick actions")
        actions_title.setObjectName("SectionTitle")
        actions_layout.addWidget(actions_title)
        actions_hint = QLabel("Jump straight into the tools you use most.")
        actions_hint.setObjectName("Subtitle")
        actions_layout.addWidget(actions_hint)
        quick_specs = [
            ("Manage events  →", "Events", "#36d6c5", "#174b54", "#112f3a"),
            ("Manage tickets  →", "Tickets", "#5798ff", "#1c3b6b", "#142747"),
            ("Open check-in gate  →", "Check-in", "#a78bfa", "#332863", "#211b42"),
            ("View analytics && reports  →", "Reports", "#fbad60", "#543519", "#362212"),
        ]
        for text, target, border_col, hover_top, hover_bot in quick_specs:
            btn = QPushButton(text)
            btn.setObjectName("SecondaryButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(43)
            btn.setStyleSheet(
                f"QPushButton#SecondaryButton:hover {{"
                f"  color: #ffffff;"
                f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {hover_top}, stop:1 {hover_bot});"
                f"  border: 1px solid {border_col};"
                f"}}"
            )
            btn.clicked.connect(lambda checked=False, name=target: self.main_win.navigate(name))
            actions_layout.addWidget(btn)
        actions_layout.addStretch()
        lower.addWidget(actions, 2)
        root.addLayout(lower, 1)

        footer = QLabel("EVENTLY  •  EVENT OPERATIONS, SIMPLIFIED")
        footer.setObjectName("Muted")
        footer.setAlignment(Qt.AlignRight)
        root.addWidget(footer)
        self.refresh_all()

    def refresh_all(self, silent=False):
        current_id = self.main_win.selected_event_id
        try:
            events = get_events()
            self.event_combo.blockSignals(True)
            self.event_combo.clear()
            self.event_ids = {}
            for event in events:
                label = f"{event['title']}  ·  {event['venue']}"
                self.event_combo.addItem(label, event["event_id"])
                self.event_ids[event["event_id"]] = label
            index = self.event_combo.findData(current_id) if current_id else 0
            if index < 0:
                index = 0
            if self.event_combo.count():
                self.event_combo.setCurrentIndex(index)
                self.main_win.selected_event_id = self.event_combo.currentData()
            else:
                self.main_win.selected_event_id = None
            self.event_combo.blockSignals(False)
            self.load_report(silent=silent)
        except Exception as error:
            self.event_combo.blockSignals(False)
            if not silent:
                QMessageBox.critical(self, "Dashboard error", str(error))

    def on_event_changed(self, index):
        if index >= 0:
            self.main_win.selected_event_id = self.event_combo.currentData()
            self.load_report()

    def load_report(self, silent=False):
        event_id = self.main_win.selected_event_id
        if event_id is None:
            self.cards["active"].set_value("0")
            self.cards["revenue"].set_value("$0.00")
            self.cards["used"].set_value("0")
            self.cards["remaining"].set_value("0")
            self.event_name.setText("No events found")
            self.event_meta.setText("Create an event to start managing ticket sales.")
            self.general_value.setText("GENERAL   —   0 active")
            self.vip_value.setText("VIP             —   0 active")
            self.general_bar.setValue(0)
            self.vip_bar.setValue(0)
            self.venue_3d.update_venue(None)
            return
        try:
            report = get_event_report(event_id)
            active = report["valid_tickets"] + report["used_tickets"]
            self.cards["active"].set_value(f"{active:,}")
            self.cards["revenue"].set_value(f"${report['revenue_usd']:,.2f}")
            self.cards["used"].set_value(f"{report['used_tickets']:,}")
            self.cards["remaining"].set_value(f"{report['remaining_tickets']:,}")
            self.event_name.setText(report["title"])
            self.event_meta.setText(
                f"{report['venue']}   •   Starts: {report['start_at']}   •   Capacity: {report['capacity']:,}"
            )

            general = report["ticket_types"].get("GENERAL", {}).get("active_tickets", 0)
            general_cap = max(0, report["capacity"] - report["vip_capacity"])
            vip = report["ticket_types"].get("VIP", {}).get("active_tickets", 0)
            vip_cap = max(0, report["vip_capacity"])

            self.general_value.setText(
                f"GENERAL   —   {general:,} active     •     {report['ticket_types']['GENERAL_REMAINING']:,} available"
            )
            self.general_bar.setValue(round((general / general_cap) * 100) if general_cap else 0)

            self.vip_value.setText(
                f"VIP             —   {vip:,} active     •     {report['ticket_types']['VIP_REMAINING']:,} available"
            )
            self.vip_bar.setValue(round((vip / vip_cap) * 100) if vip_cap else 0)
            self.venue_3d.update_venue(report)
        except Exception as error:
            if not silent:
                QMessageBox.critical(self, "Report error", str(error))


class EventDialog(QDialog):
    """Create or edit an event using the existing database API."""
    def __init__(self, parent=None, event=None):
        super().__init__(parent)
        self.event_data = event
        self.setWindowTitle("Edit Event" if event else "Create New Event")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(16)
        title = QLabel("Edit event details" if event else "Create an event")
        title.setStyleSheet("font-size:22px;font-weight:800;color:#f4f7ff;")
        subtitle = QLabel("Enter the event information and ticket pricing.")
        subtitle.setObjectName("Subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.title_input = QLineEdit()
        self.venue_input = QLineEdit()
        self.start_input = QDateTimeEdit()
        self.start_input.setCalendarPopup(True)
        self.start_input.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.start_input.setDateTime(QDateTime.currentDateTime().addDays(7))
        self.capacity_input = QSpinBox()
        self.capacity_input.setRange(1, 1_000_000)
        self.capacity_input.setValue(100)
        self.vip_capacity_input = QSpinBox()
        self.vip_capacity_input.setRange(0, 100_000)
        self.vip_capacity_input.setValue(10)
        self.general_price_input = QDoubleSpinBox()
        self.general_price_input.setRange(0, 1_000_000)
        self.general_price_input.setDecimals(2)
        self.general_price_input.setPrefix("$ ")
        self.general_price_input.setValue(25.00)
        self.vip_price_input = QDoubleSpinBox()
        self.vip_price_input.setRange(0, 1_000_000)
        self.vip_price_input.setDecimals(2)
        self.vip_price_input.setPrefix("$ ")
        self.vip_price_input.setValue(60.00)

        form.addRow("Event name", self.title_input)
        form.addRow("Venue", self.venue_input)
        form.addRow("Start date & time", self.start_input)
        form.addRow("Total capacity", self.capacity_input)
        form.addRow("VIP capacity", self.vip_capacity_input)
        form.addRow("General ticket price", self.general_price_input)
        form.addRow("VIP ticket price", self.vip_price_input)
        layout.addLayout(form)

        note = QLabel("VIP capacity must not exceed 10% of total capacity.")
        note.setObjectName("Muted")
        layout.addWidget(note)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Event")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self.validate_and_accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        if event:
            self.title_input.setText(event["title"])
            self.venue_input.setText(event["venue"])
            parsed = QDateTime.fromString(event["start_at"], "yyyy-MM-dd HH:mm:ss")
            if parsed.isValid():
                self.start_input.setDateTime(parsed)
            self.capacity_input.setValue(int(event["capacity"]))
            self.vip_capacity_input.setValue(int(event["vip_capacity"]))
            self.general_price_input.setValue(event["general_price_cents"] / 100)
            self.vip_price_input.setValue(event["vip_price_cents"] / 100)

    def validate_and_accept(self):
        if not self.title_input.text().strip() or not self.venue_input.text().strip():
            QMessageBox.warning(self, "Missing information", "Event name and venue are required.")
            return
        if self.vip_capacity_input.value() * 10 > self.capacity_input.value():
            QMessageBox.warning(self, "Invalid VIP capacity", "VIP capacity cannot exceed 10% of total capacity.")
            return
        if self.event_data is None and self.start_input.dateTime() <= QDateTime.currentDateTime():
            QMessageBox.warning(self, "Invalid date", "Event start date and time must be in the future.")
            return
        self.accept()

    def values(self):
        return (
            self.title_input.text().strip(),
            self.venue_input.text().strip(),
            self.start_input.dateTime().toString("yyyy-MM-dd HH:mm:ss"),
            self.capacity_input.value(),
            self.vip_capacity_input.value(),
            round(self.general_price_input.value() * 100),
            round(self.vip_price_input.value() * 100),
        )


class EventsPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 25)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        eyebrow = QLabel("EVENTLY  /  WORKSPACE")
        eyebrow.setObjectName("Muted")
        title = QLabel("Events Management")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Create, organize and maintain all your events in one place.")
        subtitle.setObjectName("Subtitle")
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(subtitle)
        header.addLayout(heading)
        header.addStretch()
        self.add_button = QPushButton("＋  Create Event")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.setCursor(Qt.PointingHandCursor)
        self.add_button.clicked.connect(self.add_event)
        header.addWidget(self.add_button, alignment=Qt.AlignVCenter)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by event name or venue...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_rows)
        self.search.setMaximumWidth(390)
        toolbar.addWidget(self.search)
        toolbar.addStretch()
        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_events)
        toolbar.addWidget(refresh)
        root.addLayout(toolbar)

        panel = QFrame()
        panel.setObjectName("Panel")
        add_shadow(panel, blur=28, y=9, alpha=145)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)
        table_heading = QHBoxLayout()
        label = QLabel("All events")
        label.setObjectName("SectionTitle")
        self.count_label = QLabel("0 EVENTS")
        self.count_label.setObjectName("Pill")
        table_heading.addWidget(label)
        table_heading.addStretch()
        table_heading.addWidget(self.count_label)
        panel_layout.addLayout(table_heading)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["ID", "EVENT NAME", "VENUE", "DATE & TIME", "CAPACITY", "VIP CAP", "GENERAL", "VIP"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        for col in (3, 4, 5, 6, 7):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(390)
        self.table.doubleClicked.connect(self.edit_event)
        panel_layout.addWidget(self.table)

        actions = QHBoxLayout()
        self.edit_button = QPushButton("✎  Edit Selected")
        self.edit_button.setObjectName("SecondaryButton")
        self.edit_button.setCursor(Qt.PointingHandCursor)
        self.edit_button.clicked.connect(self.edit_event)
        self.delete_button = QPushButton("⌫  Delete Selected")
        self.delete_button.setObjectName("SecondaryButton")
        self.delete_button.setCursor(Qt.PointingHandCursor)
        self.delete_button.setStyleSheet("QPushButton { color:#ff9b9b; }")
        self.delete_button.clicked.connect(self.remove_event)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        panel_layout.addLayout(actions)
        root.addWidget(panel, 1)
        self.refresh_events()

    def refresh_events(self, *_):
        try:
            events = get_events()
            self.table.setRowCount(0)
            for event in events:
                row = self.table.rowCount()
                self.table.insertRow(row)
                values = [
                    event["event_id"],
                    event["title"],
                    event["venue"],
                    event["start_at"],
                    f'{event["capacity"]:,}',
                    f'{event["vip_capacity"]:,}',
                    f'${event["general_price_cents"] / 100:.2f}',
                    f'${event["vip_price_cents"] / 100:.2f}',
                ]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if col in (0, 4, 5, 6, 7):
                        item.setTextAlignment(Qt.AlignCenter)
                    if col == 0:
                        item.setData(Qt.UserRole, event["event_id"])
                    self.table.setItem(row, col, item)
            self.count_label.setText(f"{len(events)} EVENTS")
            self.filter_rows(self.search.text())
        except Exception as error:
            QMessageBox.critical(self, "Events error", str(error))

    def filter_rows(self, text):
        query = text.strip().casefold()
        visible = 0
        for row in range(self.table.rowCount()):
            match = any(
                query in (self.table.item(row, col).text().casefold() if self.table.item(row, col) else "")
                for col in (1, 2)
            )
            self.table.setRowHidden(row, bool(query) and not match)
            if not query or match:
                visible += 1
        self.count_label.setText(f"{visible} EVENTS")

    def selected_event(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an event", "Please select an event from the table first.")
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def add_event(self, *_):
        print("[Evently] Create Event button clicked")
        try:
            dialog = EventDialog(self)
            dialog.raise_()
            dialog.activateWindow()
            if dialog.exec() == QDialog.Accepted:
                new_id = db_add_event(*dialog.values())
                self.main_win.selected_event_id = new_id
                self.refresh_events()
                self.main_win.dashboard.refresh_all()
                QMessageBox.information(
                    self,
                    "Event created",
                    f"The event was created successfully (ID: {new_id}).",
                )
        except Exception as error:
            QMessageBox.critical(self, "Could not create event", str(error))

    def edit_event(self, *_):
        event_id = self.selected_event()
        if event_id is None:
            return
        event = next((item for item in get_events() if item["event_id"] == event_id), None)
        if event is None:
            QMessageBox.warning(self, "Event not found", "Refresh the list and try again.")
            return
        dialog = EventDialog(self, event)
        if dialog.exec() == QDialog.Accepted:
            try:
                update_event(event_id, *dialog.values())
                self.refresh_events()
                self.main_win.dashboard.refresh_all()
                QMessageBox.information(self, "Event updated", "The event was updated successfully.")
            except Exception as error:
                QMessageBox.critical(self, "Could not update event", str(error))

    def remove_event(self, *_):
        event_id = self.selected_event()
        if event_id is None:
            return
        event = next((item for item in get_events() if item["event_id"] == event_id), None)
        if event is None:
            QMessageBox.warning(self, "Event not found", "Refresh the list and try again.")
            return
        answer = QMessageBox.warning(
            self, "Delete event permanently?",
            f"You are about to permanently delete '{event['title']}' and all tickets linked to it. This cannot be undone.\n\nAre you sure?",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel
        )
        if answer != QMessageBox.Yes:
            return
        try:
            delete_event(event_id)
            if self.main_win.selected_event_id == event_id:
                self.main_win.selected_event_id = None
            self.refresh_events()
            self.main_win.dashboard.refresh_all()
            QMessageBox.information(self, "Event deleted", "The event and its linked tickets were deleted.")
        except Exception as error:
            QMessageBox.critical(self, "Could not delete event", str(error))


class TicketPurchaseDialog(QDialog):
    def __init__(self, parent=None, event_report=None):
        super().__init__(parent)
        self.setWindowTitle("Issue New Ticket")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(15)
        title = QLabel("Issue a new ticket")
        title.setStyleSheet("font-size:22px;font-weight:800;color:#f4f7ff;")
        subtitle = QLabel("Enter attendee details and choose a ticket category.")
        subtitle.setObjectName("Subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        if event_report:
            early_limit = event_report["capacity"] // 5
            early_left = max(0, early_limit - event_report["active_tickets"])
            eb_text = (
                f"Early Bird active: 20% discount ({early_left} discounted slots left)"
                if early_left > 0
                else "Standard pricing active (Early Bird quota reached)"
            )
            eb_label = QLabel(eb_text)
            eb_label.setObjectName("Pill")
            layout.addWidget(eb_label)

        form = QFormLayout()
        form.setVerticalSpacing(13)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Attendee full name")
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("name@example.com")
        self.type_input = QComboBox()
        style_combobox_popup(self.type_input)
        if event_report:
            self.type_input.addItem(
                f"GENERAL (${event_report['general_price_cents'] / 100:.2f})", "GENERAL"
            )
            self.type_input.addItem(
                f"VIP (${event_report['vip_price_cents'] / 100:.2f})", "VIP"
            )
        else:
            self.type_input.addItem("GENERAL", "GENERAL")
            self.type_input.addItem("VIP", "VIP")
        form.addRow("Full name", self.name_input)
        form.addRow("Email address", self.email_input)
        form.addRow("Ticket type", self.type_input)
        layout.addLayout(form)

        note = QLabel("Max 4 active tickets per attendee per event. Existing email reuses attendee record.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        create_btn = QPushButton("Create Ticket")
        create_btn.setObjectName("PrimaryButton")
        create_btn.setCursor(Qt.PointingHandCursor)
        create_btn.clicked.connect(self.validate_form)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(create_btn)
        layout.addLayout(btn_row)

    def validate_form(self):
        name = self.name_input.text().strip()
        email = self.email_input.text().strip()
        if not name or not email:
            QMessageBox.warning(self, "Missing information", "Please enter the attendee name and email.")
            return
        if "@" not in email or "." not in email.split("@")[-1]:
            QMessageBox.warning(self, "Invalid email", "Please enter a valid email address.")
            return
        self.accept()


class TicketDetailsDialog(QDialog):
    def __init__(self, ticket, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ticket Details")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 24, 25, 24)
        layout.setSpacing(13)
        title = QLabel("Ticket details")
        title.setStyleSheet("font-size:22px;font-weight:800;color:#f4f7ff;")
        layout.addWidget(title)
        fields = [
            ("Ticket ID", ticket["ticket_id"]),
            ("Ticket code", ticket["ticket_code"]),
            ("Attendee", ticket["full_name"]),
            ("Email", ticket["email"]),
            ("Event", ticket["event_title"]),
            ("Venue", ticket["venue"]),
            ("Event date", ticket["start_at"]),
            ("Ticket type", ticket["ticket_type"]),
            ("Status", ticket["status"]),
            ("Base price", f'${ticket["base_price_cents"] / 100:.2f}'),
            ("Discount", f'{ticket["discount_percent"]}%{" (Early Bird)" if ticket["is_early_bird"] else ""}'),
            ("Final price", f'${ticket["final_price_cents"] / 100:.2f}'),
            ("Purchased at", ticket["purchased_at"]),
            ("Checked in at", ticket["checked_in_at"] or "Not checked in"),
            ("Cancelled at", ticket["cancelled_at"] or "—"),
        ]
        panel = QFrame()
        panel.setObjectName("Panel")
        grid = QFormLayout(panel)
        grid.setContentsMargins(17, 16, 17, 16)
        grid.setVerticalSpacing(10)
        for label, value in fields:
            value_label = QLabel(str(value))
            value_label.setWordWrap(True)
            value_label.setStyleSheet("color:#f0f5ff;font-weight:650;")
            grid.addRow(label, value_label)
        layout.addWidget(panel)
        close = QPushButton("Close")
        close.setObjectName("SecondaryButton")
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignRight)


class TicketsPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 25)
        root.setSpacing(17)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        eyebrow = QLabel("EVENTLY  /  SALES & ADMISSIONS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Ticket Management")
        title.setObjectName("PageTitle")
        self.event_subtitle = QLabel("Select an event from the Dashboard to manage its tickets.")
        self.event_subtitle.setObjectName("Subtitle")
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.event_subtitle)
        header.addLayout(heading)
        header.addStretch()
        self.create_button = QPushButton("＋  Issue Ticket")
        self.create_button.setObjectName("PrimaryButton")
        self.create_button.setCursor(Qt.PointingHandCursor)
        self.create_button.clicked.connect(self.issue_ticket)
        header.addWidget(self.create_button, alignment=Qt.AlignVCenter)
        root.addLayout(header)

        self.metrics = {}
        metric_row = QHBoxLayout()
        for key, label, accent in [
            ("all", "TOTAL TICKETS", "blue"),
            ("VALID", "VALID", "teal"),
            ("USED", "CHECKED IN", "violet"),
            ("CANCELLED", "CANCELLED", "orange"),
        ]:
            card = MetricCard(label, "0", "For selected event", accent)
            self.metrics[key] = card
            metric_row.addWidget(card)
        root.addLayout(metric_row)

        toolbar = QHBoxLayout()
        self.filter_combo = QComboBox()
        style_combobox_popup(self.filter_combo)
        self.filter_combo.addItem("All tickets", "ALL")
        self.filter_combo.addItem("Valid", "VALID")
        self.filter_combo.addItem("Used / checked in", "USED")
        self.filter_combo.addItem("Cancelled", "CANCELLED")
        self.filter_combo.currentIndexChanged.connect(self.apply_filters)
        self.filter_combo.setMinimumWidth(190)
        toolbar.addWidget(self.filter_combo)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search code, attendee name, email, or ID...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.apply_filters)
        self.search_input.setMaximumWidth(380)
        toolbar.addWidget(self.search_input)
        toolbar.addStretch()
        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_tickets)
        toolbar.addWidget(refresh)
        root.addLayout(toolbar)

        panel = QFrame()
        panel.setObjectName("Panel")
        add_shadow(panel, blur=28, y=9, alpha=145)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)
        table_header = QHBoxLayout()
        section = QLabel("Ticket register")
        section.setObjectName("SectionTitle")
        self.result_count = QLabel("0 RECORDS")
        self.result_count.setObjectName("Pill")
        table_header.addWidget(section)
        table_header.addStretch()
        table_header.addWidget(self.result_count)
        panel_layout.addLayout(table_header)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["ID", "TICKET CODE", "ATTENDEE", "EMAIL", "TYPE", "STATUS", "DISCOUNT", "FINAL PRICE"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        for col in (0, 1, 4, 5, 6, 7):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(340)
        self.table.doubleClicked.connect(self.show_details)
        panel_layout.addWidget(self.table)

        actions = QHBoxLayout()
        self.details_button = QPushButton("View Details")
        self.details_button.setObjectName("SecondaryButton")
        self.details_button.setCursor(Qt.PointingHandCursor)
        self.details_button.clicked.connect(self.show_details)
        self.cancel_button = QPushButton("Cancel Ticket")
        self.cancel_button.setObjectName("SecondaryButton")
        self.cancel_button.setCursor(Qt.PointingHandCursor)
        self.cancel_button.setStyleSheet("QPushButton { color:#ff9b9b; }")
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.checkin_button = QPushButton("✓  Check In")
        self.checkin_button.setObjectName("PrimaryButton")
        self.checkin_button.setCursor(Qt.PointingHandCursor)
        self.checkin_button.clicked.connect(self.checkin_selected)
        actions.addWidget(self.details_button)
        actions.addWidget(self.cancel_button)
        actions.addStretch()
        actions.addWidget(self.checkin_button)
        panel_layout.addLayout(actions)
        root.addWidget(panel, 1)
        self.tickets_cache = []

    def current_event(self):
        return self.main_win.selected_event_id

    def refresh_tickets(self, *_):
        event_id = self.current_event()
        self.table.setRowCount(0)
        if event_id is None:
            self.tickets_cache = []
            self.event_subtitle.setText("No event selected. Choose an event on the Dashboard first.")
            for card in self.metrics.values():
                card.set_value("0")
            self.result_count.setText("0 RECORDS")
            return
        try:
            event = next((e for e in get_events() if e["event_id"] == event_id), None)
            self.event_subtitle.setText(f'{event["title"]}  •  {event["venue"]}' if event else f"Event ID: {event_id}")
            self.tickets_cache = get_tickets(event_id)
            counts = {"all": len(self.tickets_cache), "VALID": 0, "USED": 0, "CANCELLED": 0}
            for ticket in self.tickets_cache:
                if ticket["status"] in counts:
                    counts[ticket["status"]] += 1
            for key, value in counts.items():
                self.metrics[key].set_value(f"{value:,}")
            self.apply_filters()
        except Exception as error:
            QMessageBox.critical(self, "Tickets error", str(error))

    def apply_filters(self, *_):
        status = self.filter_combo.currentData()
        query = self.search_input.text().strip().casefold()
        self.table.setRowCount(0)
        shown = 0
        status_colors = {
            "VALID": QColor("#6ee7d8"),
            "USED": QColor("#8db8ff"),
            "CANCELLED": QColor("#ff9b9b"),
        }
        for ticket in self.tickets_cache:
            if status != "ALL" and ticket["status"] != status:
                continue
            searchable = " ".join([
                str(ticket["ticket_code"]),
                str(ticket["attendee_id"]),
                str(ticket.get("full_name", "")),
                str(ticket.get("email", "")),
            ]).casefold()
            if query and query not in searchable:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [
                ticket["ticket_id"],
                ticket["ticket_code"],
                ticket.get("full_name", f"Attendee #{ticket['attendee_id']}"),
                ticket.get("email", "—"),
                ticket["ticket_type"],
                ticket["status"],
                f'{ticket["discount_percent"]}%',
                f'${ticket["final_price_cents"] / 100:.2f}',
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if col in (0, 1, 4, 5, 6, 7):
                    item.setTextAlignment(Qt.AlignCenter)
                if col == 0:
                    item.setData(Qt.UserRole, ticket["ticket_id"])
                if col == 5:
                    item.setForeground(status_colors.get(ticket["status"], QColor("#ffffff")))
                self.table.setItem(row, col, item)
            shown += 1
        self.result_count.setText(f"{shown} RECORDS")

    def selected_ticket_id(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a ticket", "Please select a ticket from the table first.")
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def issue_ticket(self, *_):
        event_id = self.current_event()
        if event_id is None:
            QMessageBox.information(self, "Select an event", "Choose an event on the Dashboard before issuing tickets.")
            return
        try:
            report = get_event_report(event_id)
        except Exception as error:
            QMessageBox.critical(self, "Event error", str(error))
            return
        dialog = TicketPurchaseDialog(self, report)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            attendee_id = add_attendee(dialog.name_input.text().strip(), dialog.email_input.text().strip())
            ticket_id = add_ticket(event_id, attendee_id, dialog.type_input.currentData())
            details = get_ticket_details(ticket_id)
            self.refresh_tickets()
            self.main_win.dashboard.refresh_all()
            QMessageBox.information(
                self,
                "Ticket created",
                f"Ticket issued successfully!\nCode: {details['ticket_code']}\nFinal Price: ${details['final_price_cents'] / 100:.2f}",
            )
        except Exception as error:
            QMessageBox.critical(self, "Could not issue ticket", str(error))

    def show_details(self, *_):
        ticket_id = self.selected_ticket_id()
        if ticket_id is None:
            return
        try:
            ticket = get_ticket_details(ticket_id)
            TicketDetailsDialog(ticket, self).exec()
        except Exception as error:
            QMessageBox.critical(self, "Ticket details error", str(error))

    def cancel_selected(self, *_):
        ticket_id = self.selected_ticket_id()
        if ticket_id is None:
            return
        answer = QMessageBox.question(
            self, "Cancel ticket", "Are you sure you want to cancel this ticket?",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel
        )
        if answer != QMessageBox.Yes:
            return
        try:
            cancel_ticket(ticket_id)
            self.refresh_tickets()
            self.main_win.dashboard.refresh_all()
            QMessageBox.information(self, "Ticket cancelled", "The ticket was cancelled successfully.")
        except Exception as error:
            QMessageBox.critical(self, "Cancellation failed", str(error))

    def checkin_selected(self, *_):
        ticket_id = self.selected_ticket_id()
        if ticket_id is None:
            return
        ticket = next((item for item in self.tickets_cache if item["ticket_id"] == ticket_id), None)
        if ticket is None:
            return
        try:
            check_in_ticket(ticket["ticket_code"])
            self.refresh_tickets()
            self.main_win.dashboard.refresh_all()
            QMessageBox.information(self, "Check-in complete", "Ticket checked in successfully.")
        except Exception as error:
            QMessageBox.critical(self, "Check-in failed", str(error))


class CheckInPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        self.session_logs = []

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 25)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        eyebrow = QLabel("EVENTLY  /  GATE & ADMISSIONS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Check-in Gate")
        title.setObjectName("PageTitle")
        self.subtitle = QLabel("Scan or enter a ticket code to verify eligibility and admit attendees.")
        self.subtitle.setObjectName("Subtitle")
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading)
        header.addStretch()
        refresh = QPushButton("↻  Refresh Queue")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_page)
        header.addWidget(refresh, alignment=Qt.AlignVCenter)
        root.addLayout(header)

        # Top split: Scanner / Lookup on left, Live Preview Card on right
        top_split = QHBoxLayout()
        top_split.setSpacing(16)

        scanner_panel = QFrame()
        scanner_panel.setObjectName("Panel")
        add_shadow(scanner_panel, blur=26, y=8, alpha=145)
        s_layout = QVBoxLayout(scanner_panel)
        s_layout.setContentsMargins(22, 20, 22, 20)
        s_layout.setSpacing(14)

        s_title = QLabel("Fast Ticket Verification")
        s_title.setObjectName("SectionTitle")
        s_layout.addWidget(s_title)

        s_hint = QLabel("Type or paste a 12-character Ticket Code (opens 2 hours before event start).")
        s_hint.setObjectName("Muted")
        s_hint.setWordWrap(True)
        s_layout.addWidget(s_hint)

        self.code_input = QLineEdit()
        self.code_input.setPlaceholderText("e.g. BA8F30FC9FDD")
        self.code_input.setClearButtonEnabled(True)
        self.code_input.returnPressed.connect(self.verify_and_checkin)
        self.code_input.textChanged.connect(self.preview_code)
        s_layout.addWidget(self.code_input)

        btn_row = QHBoxLayout()
        self.lookup_btn = QPushButton("Verify Code")
        self.lookup_btn.setObjectName("SecondaryButton")
        self.lookup_btn.setCursor(Qt.PointingHandCursor)
        self.lookup_btn.clicked.connect(self.lookup_code)

        self.admit_btn = QPushButton("✓  Check In Now")
        self.admit_btn.setObjectName("PrimaryButton")
        self.admit_btn.setCursor(Qt.PointingHandCursor)
        self.admit_btn.clicked.connect(self.verify_and_checkin)
        btn_row.addWidget(self.lookup_btn)
        btn_row.addWidget(self.admit_btn)
        s_layout.addLayout(btn_row)

        self.feedback_label = QLabel("Ready for next ticket scan.")
        self.feedback_label.setStyleSheet("color:#8db8ff;font-size:13px;font-weight:700;")
        self.feedback_label.setWordWrap(True)
        s_layout.addWidget(self.feedback_label)
        s_layout.addStretch()
        top_split.addWidget(scanner_panel, 2)

        preview_panel = QFrame()
        preview_panel.setObjectName("Panel")
        add_shadow(preview_panel, blur=26, y=8, alpha=145)
        p_layout = QVBoxLayout(preview_panel)
        p_layout.setContentsMargins(22, 20, 22, 20)
        p_layout.setSpacing(10)

        p_header = QHBoxLayout()
        p_title = QLabel("Ticket Pass Preview")
        p_title.setObjectName("SectionTitle")
        self.preview_status = QLabel("WAITING")
        self.preview_status.setObjectName("Pill")
        p_header.addWidget(p_title)
        p_header.addStretch()
        p_header.addWidget(self.preview_status)
        p_layout.addLayout(p_header)

        self.preview_attendee = QLabel("No ticket loaded")
        self.preview_attendee.setStyleSheet("font-size:20px;font-weight:800;color:#f4f7ff;")
        self.preview_meta = QLabel("Enter a ticket code or select a valid ticket below.")
        self.preview_meta.setObjectName("Subtitle")
        self.preview_meta.setWordWrap(True)
        self.preview_extra = QLabel("—")
        self.preview_extra.setStyleSheet("color:#c4d2e8;font-size:13px;font-weight:650;")
        self.preview_extra.setWordWrap(True)

        p_layout.addWidget(self.preview_attendee)
        p_layout.addWidget(self.preview_meta)
        p_layout.addSpacing(4)
        p_layout.addWidget(self.preview_extra)
        p_layout.addStretch()
        top_split.addWidget(preview_panel, 3)

        root.addLayout(top_split)

        # Bottom split: Valid Tickets Queue + Session Log
        bottom_split = QHBoxLayout()
        bottom_split.setSpacing(16)

        queue_panel = QFrame()
        queue_panel.setObjectName("Panel")
        add_shadow(queue_panel, blur=26, y=8, alpha=145)
        q_layout = QVBoxLayout(queue_panel)
        q_layout.setContentsMargins(16, 16, 16, 16)
        q_layout.setSpacing(10)

        q_header = QHBoxLayout()
        q_title = QLabel("Valid tickets ready for check-in")
        q_title.setObjectName("SectionTitle")
        self.queue_count = QLabel("0 VALID")
        self.queue_count.setObjectName("Pill")
        q_header.addWidget(q_title)
        q_header.addStretch()
        q_header.addWidget(self.queue_count)
        q_layout.addLayout(q_header)

        self.queue_table = QTableWidget(0, 4)
        self.queue_table.setHorizontalHeaderLabels(["TICKET CODE", "ATTENDEE", "EMAIL", "TYPE"])
        self.queue_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.queue_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.queue_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.queue_table.setAlternatingRowColors(True)
        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.queue_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.queue_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.queue_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.queue_table.clicked.connect(self.select_from_queue)
        self.queue_table.doubleClicked.connect(self.checkin_from_queue)
        q_layout.addWidget(self.queue_table)
        bottom_split.addWidget(queue_panel, 3)

        log_panel = QFrame()
        log_panel.setObjectName("Panel")
        add_shadow(log_panel, blur=26, y=8, alpha=145)
        l_layout = QVBoxLayout(log_panel)
        l_layout.setContentsMargins(16, 16, 16, 16)
        l_layout.setSpacing(10)
        l_title = QLabel("Recent gate activity")
        l_title.setObjectName("SectionTitle")
        l_layout.addWidget(l_title)

        self.log_table = QTableWidget(0, 3)
        self.log_table.setHorizontalHeaderLabels(["TIME", "CODE", "RESULT"])
        self.log_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.log_table.setAlternatingRowColors(True)
        self.log_table.verticalHeader().setVisible(False)
        self.log_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.log_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.log_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        l_layout.addWidget(self.log_table)
        bottom_split.addWidget(log_panel, 2)

        root.addLayout(bottom_split, 1)

    def refresh_page(self, *_):
        event_id = self.main_win.selected_event_id
        self.queue_table.setRowCount(0)
        if event_id is None:
            self.subtitle.setText("No event selected on Dashboard — you can still verify any ticket by code.")
            self.queue_count.setText("0 VALID")
            return
        try:
            event = next((e for e in get_events() if e["event_id"] == event_id), None)
            self.subtitle.setText(
                f"Active event: {event['title']}  •  {event['venue']}  •  Starts {event['start_at']}"
                if event else "Check-in Gate"
            )
            tickets = [t for t in get_tickets(event_id) if t["status"] == "VALID"]
            for ticket in tickets:
                row = self.queue_table.rowCount()
                self.queue_table.insertRow(row)
                vals = [
                    ticket["ticket_code"],
                    ticket.get("full_name", f"Attendee #{ticket['attendee_id']}"),
                    ticket.get("email", "—"),
                    ticket["ticket_type"],
                ]
                for col, val in enumerate(vals):
                    item = QTableWidgetItem(str(val))
                    if col in (0, 3):
                        item.setTextAlignment(Qt.AlignCenter)
                    self.queue_table.setItem(row, col, item)
            self.queue_count.setText(f"{len(tickets)} VALID")
        except Exception as error:
            QMessageBox.critical(self, "Check-in queue error", str(error))

    def preview_code(self, text):
        code = text.strip().upper()
        if len(code) >= 8:
            try:
                ticket = get_ticket_by_code(code)
                self._render_preview(ticket)
                return
            except Exception:
                pass
        if not code:
            self.preview_status.setText("WAITING")
            self.preview_attendee.setText("No ticket loaded")
            self.preview_meta.setText("Enter a ticket code or select a valid ticket below.")
            self.preview_extra.setText("—")

    def _render_preview(self, ticket):
        self.preview_status.setText(ticket["status"])
        self.preview_attendee.setText(ticket["full_name"])
        self.preview_meta.setText(f"{ticket['email']}  •  {ticket['event_title']} ({ticket['venue']})")
        eb = "  •  Early Bird 20% Off" if ticket["is_early_bird"] else ""
        self.preview_extra.setText(
            f"Code: {ticket['ticket_code']}   |   Type: {ticket['ticket_type']}   |   "
            f"Paid: ${ticket['final_price_cents'] / 100:.2f}{eb}\nEvent Starts: {ticket['start_at']}"
        )

    def lookup_code(self, *_):
        code = self.code_input.text().strip().upper()
        if not code:
            QMessageBox.information(self, "Enter code", "Please enter a ticket code first.")
            return
        try:
            ticket = get_ticket_by_code(code)
            self._render_preview(ticket)
            self.feedback_label.setText(f"Ticket {ticket['ticket_code']} found — Status: {ticket['status']}.")
            self.feedback_label.setStyleSheet("color:#6ee7d8;font-size:13px;font-weight:700;")
        except Exception as error:
            self.preview_status.setText("NOT FOUND")
            self.preview_attendee.setText("Ticket not found")
            self.preview_meta.setText(str(error))
            self.preview_extra.setText("—")
            self.feedback_label.setText(str(error))
            self.feedback_label.setStyleSheet("color:#ff9b9b;font-size:13px;font-weight:700;")

    def _add_log(self, code, result, ok):
        now = datetime.now().strftime("%H:%M:%S")
        self.log_table.insertRow(0)
        for col, val in enumerate((now, code, result)):
            item = QTableWidgetItem(val)
            if col == 2:
                item.setForeground(QColor("#6ee7d8") if ok else QColor("#ff9b9b"))
            self.log_table.setItem(0, col, item)

    def verify_and_checkin(self, *_):
        code = self.code_input.text().strip().upper()
        if not code:
            QMessageBox.information(self, "Enter code", "Please enter a ticket code to check in.")
            return
        try:
            ticket = get_ticket_by_code(code)
            self._render_preview(ticket)
            check_in_ticket(code)
            updated = get_ticket_by_code(code)
            self._render_preview(updated)
            self.feedback_label.setText(f"✓ Checked in {updated['full_name']} ({updated['ticket_type']}).")
            self.feedback_label.setStyleSheet("color:#6ee7d8;font-size:13px;font-weight:700;")
            self._add_log(code, "CHECKED IN", True)
            self.code_input.blockSignals(True)
            self.code_input.clear()
            self.code_input.blockSignals(False)
            self.refresh_page()
            self.main_win.dashboard.refresh_all(silent=True)
        except Exception as error:
            self.feedback_label.setText(f"✕ {error}")
            self.feedback_label.setStyleSheet("color:#ff9b9b;font-size:13px;font-weight:700;")
            self._add_log(code, str(error), False)

    def select_from_queue(self, *_):
        row = self.queue_table.currentRow()
        if row >= 0:
            code = self.queue_table.item(row, 0).text()
            self.code_input.blockSignals(True)
            self.code_input.setText(code)
            self.code_input.blockSignals(False)
            self.lookup_code()

    def checkin_from_queue(self, *_):
        self.select_from_queue()
        self.verify_and_checkin()


class ReportsPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        self.current_report = None

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 25)
        root.setSpacing(18)

        header = QHBoxLayout()
        heading = QVBoxLayout()
        eyebrow = QLabel("EVENTLY  /  ANALYTICS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Reports & Analytics")
        title.setObjectName("PageTitle")
        self.subtitle = QLabel("Detailed revenue, capacity utilization, and attendance metrics.")
        self.subtitle.setObjectName("Subtitle")
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading)
        header.addStretch()

        self.export_btn = QPushButton("↓  Export CSV")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(self.export_csv)
        header.addWidget(self.export_btn, alignment=Qt.AlignVCenter)

        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_report)
        header.addWidget(refresh, alignment=Qt.AlignVCenter)
        root.addLayout(header)

        self.cards = {}
        kpi_row = QHBoxLayout()
        for key, label, accent in [
            ("issued", "TOTAL ISSUED", "blue"),
            ("active", "ACTIVE TICKETS", "teal"),
            ("attendance", "ATTENDANCE RATE", "violet"),
            ("revenue", "TOTAL REVENUE", "orange"),
        ]:
            card = MetricCard(label, "0", "Selected event", accent)
            self.cards[key] = card
            kpi_row.addWidget(card)
        root.addLayout(kpi_row)

        panel = QFrame()
        panel.setObjectName("Panel")
        add_shadow(panel, blur=28, y=9, alpha=145)
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(20, 18, 20, 18)
        p_layout.setSpacing(14)

        p_header = QHBoxLayout()
        p_title = QLabel("Ticket Tier Breakdown")
        p_title.setObjectName("SectionTitle")
        self.eb_pill = QLabel("EARLY BIRD: 0")
        self.eb_pill.setObjectName("Pill")
        p_header.addWidget(p_title)
        p_header.addStretch()
        p_header.addWidget(self.eb_pill)
        p_layout.addLayout(p_header)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["TIER", "CAPACITY", "ISSUED", "VALID", "USED", "CANCELLED", "REMAINING", "REVENUE"]
        )
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 8):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.table.setMaximumHeight(190)
        p_layout.addWidget(self.table)

        self.capacity_label = QLabel("Overall Event Occupancy: 0%")
        self.capacity_label.setStyleSheet("color:#d6e2f5;font-size:13px;font-weight:700;")
        self.capacity_bar = QProgressBar()
        p_layout.addWidget(self.capacity_label)
        p_layout.addWidget(self.capacity_bar)

        root.addWidget(panel, 1)

    def refresh_report(self, *_):
        event_id = self.main_win.selected_event_id
        self.table.setRowCount(0)
        self.current_report = None
        if event_id is None:
            self.subtitle.setText("No event selected. Choose an event on the Dashboard first.")
            for key in ("issued", "active"):
                self.cards[key].set_value("0")
            self.cards["attendance"].set_value("0%")
            self.cards["revenue"].set_value("$0.00")
            self.eb_pill.setText("EARLY BIRD: 0")
            self.capacity_bar.setValue(0)
            return
        try:
            report = get_event_report(event_id)
            self.current_report = report
            self.subtitle.setText(f"{report['title']}  •  {report['venue']}  •  {report['start_at']}")

            active = report["active_tickets"]
            used = report["used_tickets"]
            att_rate = round((used / active) * 100) if active else 0
            occ_rate = round((active / report["capacity"]) * 100) if report["capacity"] else 0

            self.cards["issued"].set_value(f"{report['total_issued']:,}")
            self.cards["active"].set_value(f"{active:,}")
            self.cards["attendance"].set_value(f"{att_rate}%")
            self.cards["revenue"].set_value(f"${report['revenue_usd']:,.2f}")
            self.eb_pill.setText(f"EARLY BIRD ACTIVE: {report.get('early_bird_tickets', 0):,}")

            self.capacity_label.setText(
                f"Overall Event Occupancy: {active:,} / {report['capacity']:,} ({occ_rate}%)"
            )
            self.capacity_bar.setValue(occ_rate)

            general_stats = report["ticket_types"].get("GENERAL", {})
            vip_stats = report["ticket_types"].get("VIP", {})
            rows = [
                (
                    "GENERAL",
                    report["capacity"] - report["vip_capacity"],
                    general_stats.get("total_issued", 0),
                    general_stats.get("valid_tickets", 0),
                    general_stats.get("used_tickets", 0),
                    general_stats.get("cancelled_tickets", 0),
                    report["ticket_types"]["GENERAL_REMAINING"],
                    f"${general_stats.get('revenue_usd', 0.0):,.2f}",
                ),
                (
                    "VIP",
                    report["vip_capacity"],
                    vip_stats.get("total_issued", 0),
                    vip_stats.get("valid_tickets", 0),
                    vip_stats.get("used_tickets", 0),
                    vip_stats.get("cancelled_tickets", 0),
                    report["ticket_types"]["VIP_REMAINING"],
                    f"${vip_stats.get('revenue_usd', 0.0):,.2f}",
                ),
            ]
            for row_data in rows:
                row = self.table.rowCount()
                self.table.insertRow(row)
                for col, val in enumerate(row_data):
                    item = QTableWidgetItem(str(val))
                    if col > 0:
                        item.setTextAlignment(Qt.AlignCenter)
                    self.table.setItem(row, col, item)
        except Exception as error:
            QMessageBox.critical(self, "Reports error", str(error))

    def export_csv(self, *_):
        if self.current_report is None:
            QMessageBox.information(self, "No report", "Select an event with data before exporting.")
            return
        safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in self.current_report["title"])
        default_name = f"{safe_title}_report.csv"
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Event Report", default_name, "CSV Files (*.csv)"
        )
        if not file_path:
            return
        try:
            tickets = get_tickets(self.current_report["event_id"])
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Event", self.current_report["title"]])
                writer.writerow(["Venue", self.current_report["venue"]])
                writer.writerow(["Start At", self.current_report["start_at"]])
                writer.writerow(["Total Capacity", self.current_report["capacity"]])
                writer.writerow(["Active Tickets", self.current_report["active_tickets"]])
                writer.writerow(["Used / Checked In", self.current_report["used_tickets"]])
                writer.writerow(["Cancelled", self.current_report["cancelled_tickets"]])
                writer.writerow(["Total Revenue (USD)", f"{self.current_report['revenue_usd']:.2f}"])
                writer.writerow([])
                writer.writerow([
                    "Ticket ID", "Ticket Code", "Attendee", "Email", "Type",
                    "Status", "Base Price ($)", "Discount (%)", "Final Price ($)", "Purchased At", "Checked In At"
                ])
                for t in tickets:
                    writer.writerow([
                        t["ticket_id"], t["ticket_code"], t.get("full_name", ""), t.get("email", ""),
                        t["ticket_type"], t["status"], f"{t['base_price_cents']/100:.2f}",
                        t["discount_percent"], f"{t['final_price_cents']/100:.2f}",
                        t["purchased_at"], t["checked_in_at"] or ""
                    ])
            QMessageBox.information(self, "Export complete", f"Report saved to:\n{file_path}")
        except Exception as error:
            QMessageBox.critical(self, "Export failed", str(error))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Evently | Event Ticketing System")
        self.resize(1440, 900)
        self.setMinimumSize(1120, 720)
        self.selected_event_id = None

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(18)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(232)
        add_shadow(sidebar, blur=35, y=10, alpha=160)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 24, 17, 20)
        side.setSpacing(8)
        brand_row = QHBoxLayout()
        brand = QLabel("EVENT")
        brand.setObjectName("Brand")
        accent = QLabel("LY")
        accent.setObjectName("BrandAccent")
        brand_row.addWidget(brand)
        brand_row.addWidget(accent)
        brand_row.addStretch()
        side.addLayout(brand_row)
        tagline = QLabel("TICKETING & EXPERIENCE")
        tagline.setObjectName("Muted")
        side.addWidget(tagline)
        side.addSpacing(27)
        menu_label = QLabel("WORKSPACE")
        menu_label.setObjectName("Muted")
        side.addWidget(menu_label)

        self.nav_buttons = {}
        for name, symbol in [
            ("Dashboard", "◈"),
            ("Events", "▦"),
            ("Tickets", "▤"),
            ("Check-in", "✓"),
            ("Reports", "▥"),
        ]:
            button = QPushButton(f"{symbol}     {name}")
            button.setObjectName("NavButton")
            button.setCursor(Qt.PointingHandCursor)
            button.setProperty("active", name == "Dashboard")
            button.clicked.connect(lambda checked=False, n=name: self.navigate(n))
            side.addWidget(button)
            self.nav_buttons[name] = button
        side.addStretch()

        user_panel = QFrame()
        user_panel.setStyleSheet(
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1b2d4a,stop:1 #132036);"
            "border:1px solid #2a3d5b;border-radius:14px;"
        )
        user_layout = QVBoxLayout(user_panel)
        user_layout.setContentsMargins(12, 12, 12, 12)
        role_lbl = QLabel("ADMINISTRATOR")
        role_lbl.setStyleSheet("color:#36d6c5;font-size:11px;font-weight:800;")
        ws_lbl = QLabel("Event Management Workspace")
        ws_lbl.setStyleSheet("color:#d6e2f5;font-size:12px;")
        user_layout.addWidget(role_lbl)
        user_layout.addWidget(ws_lbl)
        side.addWidget(user_panel)
        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage(self)
        self.events_page = EventsPage(self)
        self.tickets_page = TicketsPage(self)
        self.checkin_page = CheckInPage(self)
        self.reports_page = ReportsPage(self)

        for page in (
            self.dashboard,
            self.events_page,
            self.tickets_page,
            self.checkin_page,
            self.reports_page,
        ):
            self.stack.addWidget(page)
        layout.addWidget(self.stack, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._auto_refresh)
        self.timer.start(15000)

    def _auto_refresh(self):
        if self.stack.currentWidget() is self.dashboard and QApplication.activeModalWidget() is None:
            self.dashboard.refresh_all(silent=True)

    def navigate(self, name):
        if name == "Dashboard":
            self.stack.setCurrentWidget(self.dashboard)
            self.dashboard.refresh_all()
        elif name == "Events":
            self.events_page.refresh_events()
            self.stack.setCurrentWidget(self.events_page)
        elif name == "Tickets":
            self.tickets_page.refresh_tickets()
            self.stack.setCurrentWidget(self.tickets_page)
        elif name == "Check-in":
            self.checkin_page.refresh_page()
            self.stack.setCurrentWidget(self.checkin_page)
        elif name == "Reports":
            self.reports_page.refresh_report()
            self.stack.setCurrentWidget(self.reports_page)

        for key, button in self.nav_buttons.items():
            button.setProperty("active", key == name)
            button.style().unpolish(button)
            button.style().polish(button)


def main():
    print(f"[Evently] Active database: {DB_PATH}")
    os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--ignore-gpu-blocklist")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
