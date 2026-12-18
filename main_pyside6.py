from contextlib import contextmanager
import csv
import math
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import (
    Qt, QTimer, QDateTime, QUrl, QPoint, QPointF, QRect, QObject, QEvent,
    QAbstractAnimation, QPropertyAnimation, QVariantAnimation,
    QParallelAnimationGroup, QEasingCurve
)
from PySide6.QtGui import (
    QColor, QPainter, QPen, QBrush, QFont, QPalette, QPolygonF,
    QLinearGradient, QRadialGradient, QPixmap
)
from PySide6.QtWidgets import (
    QTabWidget,
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QComboBox, QMessageBox,
    QStackedWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QLineEdit, QDialog, QFormLayout,
    QSpinBox, QDoubleSpinBox, QDateTimeEdit, QDialogButtonBox,
    QAbstractItemView, QProgressBar, QFileDialog, QListView,
    QScrollArea, QSizePolicy, QCheckBox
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
    from venue_3d import (
        build_3d_venue_figure,
        build_3d_venue_payload_json,
        get_plotly_js_path,
        get_plotly_shell_html,
    )
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

from database.database_manager import (
    DB_PATH,
    DEFAULT_SETTINGS,
    get_all_settings, update_settings, reset_settings_to_defaults,
    backup_database, restore_database, get_db_diagnostics,
    get_event_report, get_events, add_event as db_add_event, update_event, delete_event,
    get_tickets, get_ticket_details, get_ticket_by_code, add_attendee,
    add_ticket, cancel_ticket, check_in_ticket
)


_ANIMATIONS_ENABLED = True

def _ensure_ui_icons():
    """Write tiny crisp SVG icons once to temp dir for reliable Qt6 QSS rendering on Windows."""
    icon_dir = Path(tempfile.gettempdir()) / "evently_ui_icons"
    icon_dir.mkdir(parents=True, exist_ok=True)
    svgs = {
        "check_dark.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18"><path d="M4 9.5L7.3 12.8L14 5.5" fill="none" stroke="#06151b" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        "chevron_down.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12"><path d="M2.5 4.2L6 7.8L9.5 4.2" fill="none" stroke="#a9bcd8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        "arrow_up.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12"><path d="M2.5 7.6L6 4.0L9.5 7.6" fill="none" stroke="#a9bcd8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
        "arrow_down.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12"><path d="M2.5 4.4L6 8.0L9.5 4.4" fill="none" stroke="#a9bcd8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    }
    paths = {}
    for name, svg in svgs.items():
        p = icon_dir / name
        if not p.exists():
            p.write_text(svg, encoding="utf-8")
        paths[name] = p.as_posix()
    return paths


_UI_ICONS = _ensure_ui_icons()

APP_STYLE = """
* { font-family: 'Segoe UI'; }
QMainWindow {
    background-color: #070c17;
    color: #e8eefb;
}
QWidget#Root {
    background: transparent;
    color: #e8eefb;
}
QLabel#StatusBadge {
    border-radius: 8px;
    padding: 0px 8px;
    font-size: 10px;
    font-weight: 800;
    color: #e8eefb;
    background: #1c2d47;
    border: 1px solid #2e4870;
}
QLabel#StatusBadge[status="VALID"] {
    color: #6ee7d8;
    background: #123c43;
    border: 1px solid #1b5d63;
}
QLabel#StatusBadge[status="USED"] {
    color: #8db8ff;
    background: #172d52;
    border: 1px solid #284c87;
}
QLabel#StatusBadge[status="CANCELLED"] {
    color: #ff9b9b;
    background: #451c22;
    border: 1px solid #7a303b;
}

/* Transparent ScrollArea wrapper blending into Root */
QScrollArea#PageScroll, QScrollArea#DialogScroll {
    background: transparent;
    border: none;
}
QScrollArea#PageScroll > QWidget > QWidget,
QScrollArea#DialogScroll > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: #0c1524;
    width: 10px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2b4266;
    min-height: 28px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #36d6c5;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #0c1524;
    height: 10px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #2b4266;
    min-width: 28px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background: #36d6c5;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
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
    padding: 11px 15px;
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
QFrame#MetricCard:hover {
    border-top: 3px solid #36d6c5;
    border-left: 1px solid #36d6c5;
    border-right: 1px solid #2b6f75;
    border-bottom: 3px solid #163d47;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #21375a, stop:1 #122038);
}

QLabel#MetricLabel { color: #91a1bb; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; }
QLabel#MetricValue { color: #f5f8ff; font-size: 27px; font-weight: 800; }
QLabel#MetricHint { color: #71839f; font-size: 11px; }

/* Upgraded 3D Event ComboBox (per-widget minimum widths set in Python) */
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
    padding: 8px 14px;
    min-height: 24px;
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
    width: 38px;
    border-left: 1px solid #304762;
    border-top-right-radius: 13px;
    border-bottom-right-radius: 13px;
}
QComboBox::down-arrow {
    image: url({CHECK_DOWN});
    width: 12px;
    height: 12px;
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
QComboBox QListView::item:hover {
    background-color: #203d56;
    color: #50e1d0;
}
QComboBox QAbstractItemView::item:selected,
QComboBox QListView::item:selected {
    background-color: #176b73;
    color: #ffffff;
}

/* 3D Buttons */
QPushButton#PrimaryButton {
    color: #06151b;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #62f0df, stop:1 #22aebc);
    border-top: 1px solid #96fff3;
    border-bottom: 2px solid #137682;
    border-radius: 11px;
    padding: 9px 18px;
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
    padding: 9px 16px;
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
    padding: 9px 12px;
    min-height: 20px;
    selection-background-color: #176b73;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateTimeEdit:focus {
    border: 1px solid #50e1d0;
    background: #101d33;
}

/* Tables (row height enforced by lock_table_layout) */
QTableWidget {
    background: #101b2e;
    alternate-background-color: #15233a;
    color: #e8eefb;
    border: 1px solid #263a57;
    border-radius: 14px;
    gridline-color: #22334c;
    selection-background-color: #174d62;
    selection-color: #ffffff;
    padding: 4px;
}
QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #203452, stop:1 #17263d);
    color: #a9bcd8;
    border: 0;
    border-bottom: 1px solid #304563;
    padding: 10px 8px;
    font-weight: 800;
    font-size: 12px;
}
QTableWidget::item {
    padding: 0px 8px;
}

/* Progress Bars */
QProgressBar {
    background: #0c1524;
    border: 1px solid #253856;
    border-radius: 7px;
    text-align: center;
    color: #e8eefb;
    font-size: 11px;
    font-weight: 700;
    min-height: 18px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22aebc, stop:1 #50e1d0);
    border-radius: 6px;
}

QDialog, QMessageBox { background: #101a2d; color: #e8eefb; }
QDialog QLabel, QMessageBox QLabel { color: #e8eefb; }

/* Dark Theme Form Labels & Eyebrow */
QLabel#Eyebrow {
    color: #36d6c5;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.4px;
}
QLabel#FieldLabel {
    color: #e8eefb;
    font-size: 13px;
    font-weight: 600;
}
QLabel#HelperText {
    color: #94a3b8;
    font-size: 12px;
}

/* Settings Cards matching Evently Panel + subtle top accent */
QFrame#SettingsCard {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #15243c, stop:1 #0f1a2d);
    border-top: 2px solid #2b6f75;
    border-left: 1px solid #233754;
    border-right: 1px solid #142136;
    border-bottom: 2px solid #0a111f;
    border-radius: 18px;
}
QFrame#SettingsCard QLabel {
    color: #e8eefb;
}
QFrame#SettingsCard QLabel#SectionTitle {
    color: #f1f5f9;
    font-size: 15px;
    font-weight: 800;
}
QFrame#SettingsCard QLabel#HelperText {
    color: #94a3b8;
    font-size: 12px;
}
QFrame#SettingsSubCard {
    background: #0d182b;
    border: 1px solid #1f3352;
    border-radius: 12px;
}

/* Custom Dark CheckBox with Teal Checked Fill */
QCheckBox {
    color: #e8eefb;
    font-size: 13px;
    font-weight: 600;
    spacing: 10px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    background: #0d182b;
    border: 1.5px solid #2b4266;
}
QCheckBox::indicator:hover {
    border: 1.5px solid #36d6c5;
    background: #12213b;
}
QCheckBox::indicator:checked {
    background: #36d6c5;
    border: 1.5px solid #36d6c5;
    image: url({CHECK_ICON});
}
QCheckBox::indicator:checked:hover {
    background: #50e1d0;
    border: 1.5px solid #50e1d0;
}
QCheckBox:disabled {
    color: #64748b;
}

/* Crisp SpinBox / DoubleSpinBox with Visible Arrows & Disabled State */
QSpinBox, QDoubleSpinBox {
    min-height: 38px;
    max-height: 40px;
    padding: 4px 32px 4px 12px;
    font-size: 13px;
    background: #0d182b;
    color: #f1f5f9;
    border: 1px solid #243857;
    border-radius: 8px;
}

QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #36d6c5;
}

QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 28px;
    height: 19px;
    border-left: 1px solid #243857;
    border-bottom: 1px solid #1b2c47;
    border-top-right-radius: 8px;
    background: #13223b;
}

QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 28px;
    height: 19px;
    border-left: 1px solid #243857;
    border-bottom-right-radius: 8px;
    background: #13223b;
}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background: #1c3152;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #1f395e;
}
QSpinBox::up-button:disabled, QSpinBox::down-button:disabled,
QDoubleSpinBox::up-button:disabled, QDoubleSpinBox::down-button:disabled {
    background: #0c1626;
    border-left: 1px solid #182740;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url({ARROW_UP});
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url({ARROW_DOWN});
    width: 10px;
    height: 10px;
}
""".replace("{CHECK_DOWN}", _UI_ICONS["chevron_down.svg"]).replace("{CHECK_ICON}", _UI_ICONS["check_dark.svg"]).replace("{ARROW_UP}", _UI_ICONS["arrow_up.svg"]).replace("{ARROW_DOWN}", _UI_ICONS["arrow_down.svg"])


def style_combobox_popup(combo):
    """Apply clean spacing and dark theme styling to QComboBox dropdown popup."""
    view = QListView()
    view.setSpacing(6)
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
            min-height: 22px;
            border-radius: 6px;
        }
        QListView::item:hover, QListView::item:selected {
            background-color: #176b73;
            color: #ffffff;
        }
    """)
    container = view.parentWidget()
    if container is not None:
        container.setStyleSheet("background-color: #0b1324; border: none;")


def add_shadow(widget, blur=28, y=9, alpha=140):
    """Zero-cost no-op (shadows removed to eliminate Qt6 software blur overhead)."""
    return None


# =============================================================================
# Ultra-Lightweight Motion System (0% idle CPU, zero blur/opacity effects)
# =============================================================================

class SidebarActiveBackdrop(QFrame):
    """Translucent rounded highlight sitting behind the active sidebar button."""
    def __init__(self, sidebar, radius=10):
        super().__init__(sidebar)
        self._current_button = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            f"background-color: rgba(54, 214, 197, 0.10);"
            f"border: 1px solid rgba(54, 214, 197, 0.22);"
            f"border-radius: {radius}px;"
        )
        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()

    def _target_rect(self, button):
        parent = self.parentWidget()
        if parent is None or button is None:
            return QRect()
        top_left = button.mapTo(parent, QPoint(0, 0))
        return QRect(top_left.x(), top_left.y(), button.width(), button.height())

    def move_to(self, button, animate=True):
        if button is None:
            return
        self._current_button = button
        target = self._target_rect(button)
        if not target.isValid() or button.height() <= 0:
            return
        if self._anim.state() == QAbstractAnimation.State.Running:
            self._anim.stop()
        self.lower()
        if not animate or not self.isVisible():
            self.setGeometry(target)
            self.show()
            return
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(target)
        self._anim.start()

    def sync_position(self, animate=False):
        if self._current_button is not None:
            self.move_to(self._current_button, animate=animate)


class SidebarActiveIndicator(QFrame):
    """Flat, lightweight 4px rounded teal bar indicating the active sidebar button."""
    def __init__(self, sidebar, color="#36d6c5", width=4, v_inset=8, x_offset=6):
        super().__init__(sidebar)
        self._width = width
        self._v_inset = v_inset
        self._x_offset = x_offset
        self._current_button = None
        self.setFixedWidth(width)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setStyleSheet(
            f"background-color: {color}; border: none; border-radius: {width // 2}px;"
        )
        self._anim = QPropertyAnimation(self, b"geometry", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()

    def _target_rect(self, button):
        parent = self.parentWidget()
        if parent is None or button is None:
            return QRect()
        top_left = button.mapTo(parent, QPoint(0, 0))
        h = max(18, button.height() - self._v_inset * 2)
        return QRect(self._x_offset, top_left.y() + self._v_inset, self._width, h)

    def move_to(self, button, animate=True):
        if button is None:
            return
        self._current_button = button
        target = self._target_rect(button)
        if not target.isValid() or button.height() <= 0:
            return
        if self._anim.state() == QAbstractAnimation.State.Running:
            self._anim.stop()
        self.raise_()
        if not animate or not self.isVisible():
            self.setGeometry(target)
            self.show()
            return
        self._anim.setStartValue(self.geometry())
        self._anim.setEndValue(target)
        self._anim.start()

    def sync_position(self, animate=False):
        if self._current_button is not None:
            self.move_to(self._current_button, animate=animate)


class AnimatedGradientBackground(QWidget):
    """
    Cached static luxury dark gradient canvas (0% idle CPU).
    Renders the deep navy + subtle teal/blue/violet ambient orbs into a QPixmap
    ONLY when the widget resizes; paintEvent performs a single blit.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)
        self._pixmap = QPixmap()
        self._cached_size = None

    def _rebuild_pixmap(self):
        size = self.size()
        if size.width() <= 0 or size.height() <= 0:
            return
        w, h = float(size.width()), float(size.height())
        pm = QPixmap(size)
        painter = QPainter(pm)

        # Deep navy base gradient (#070c17 -> #0d172c)
        base_grad = QLinearGradient(0.0, 0.0, w, h)
        base_grad.setColorAt(0.0, QColor("#070c17"))
        base_grad.setColorAt(1.0, QColor("#0d172c"))
        painter.fillRect(pm.rect(), base_grad)

        max_dim = max(w, h)

        # Subtle static ambient orbs (low alpha so cards/tables remain razor-sharp)
        for cx, cy, rad, color in (
            (w * 0.18, h * 0.16, max_dim * 0.48, QColor(54, 214, 197, 34)),   # Teal
            (w * 0.82, h * 0.78, max_dim * 0.52, QColor(59, 130, 246, 30)),   # Royal Blue
            (w * 0.54, h * 0.28, max_dim * 0.42, QColor(99, 102, 241, 22)),   # Deep Violet
        ):
            grad = QRadialGradient(cx, cy, rad)
            grad.setColorAt(0.0, color)
            grad.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
            painter.fillRect(pm.rect(), grad)

        painter.end()
        self._pixmap = pm
        self._cached_size = size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rebuild_pixmap()

    def paintEvent(self, event):
        if self._pixmap.isNull() or self._cached_size != self.size():
            self._rebuild_pixmap()
        if not self._pixmap.isNull():
            painter = QPainter(self)
            painter.drawPixmap(0, 0, self._pixmap)


def animate_progress_bar(bar, target_value, duration=260):
    """Lightweight snappy QProgressBar transition (OutCubic)."""
    if bar is None:
        return
    target = max(bar.minimum(), min(bar.maximum(), int(round(target_value))))
    prev_anim = getattr(bar, "_progress_anim", None)
    if prev_anim is not None:
        try:
            if prev_anim.state() == QAbstractAnimation.State.Running:
                prev_anim.stop()
        except RuntimeError:
            pass
        bar._progress_anim = None

    if not _ANIMATIONS_ENABLED:
        bar.setValue(target)
        return
    if bar.value() == target:
        return

    anim = QPropertyAnimation(bar, b"value", bar)
    anim.setDuration(duration)
    anim.setStartValue(bar.value())
    anim.setEndValue(target)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.finished.connect(lambda: setattr(bar, "_progress_anim", None))
    bar._progress_anim = anim
    anim.start()


def animate_kpi_value(label, target_value, fmt="{:,.0f}", duration=220):
    """
    Crisp, fast KPI counter roll-up (220ms max, OutCubic) using QVariantAnimation.
    Guarantees exact final formatting ($, %, commas) when finished.
    """
    is_int = isinstance(target_value, int) and not isinstance(target_value, bool)
    start_val = getattr(label, "_kpi_current", 0.0)
    target_num = float(target_value)

    prev_anim = getattr(label, "_kpi_anim", None)
    if prev_anim is not None:
        try:
            if prev_anim.state() == QAbstractAnimation.State.Running:
                prev_anim.stop()
        except RuntimeError:
            pass
        label._kpi_anim = None

    if not _ANIMATIONS_ENABLED or abs(float(start_val) - target_num) < 1e-9:
        label._kpi_current = target_num
        label.setText(fmt.format(target_value))
        return False

    anim = QVariantAnimation(label)
    anim.setDuration(duration)
    anim.setStartValue(float(start_val))
    anim.setEndValue(target_num)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _on_value_changed(val):
        try:
            num = float(val)
        except (TypeError, ValueError):
            return
        label._kpi_current = num
        label.setText(fmt.format(int(round(num))) if is_int else fmt.format(num))

    def _on_finished():
        label._kpi_current = target_num
        label.setText(fmt.format(target_value))
        if getattr(label, "_kpi_anim", None) is anim:
            label._kpi_anim = None

    anim.valueChanged.connect(_on_value_changed)
    anim.finished.connect(_on_finished)
    label._kpi_anim = anim
    anim.start()
    return True


def fade_in_dialog(dialog, duration=120):
    """Lightweight opacity-only dialog fade-in (120ms max, OutCubic)."""
    if dialog is None or getattr(dialog, "_faded_in", False):
        return
    if not _ANIMATIONS_ENABLED:
        dialog._faded_in = True
        dialog.setWindowOpacity(1.0)
        return
    dialog._faded_in = True
    dialog.setWindowOpacity(0.0)

    anim = QPropertyAnimation(dialog, b"windowOpacity", dialog)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _on_finished():
        dialog.setWindowOpacity(1.0)
        if getattr(dialog, "_fade_anim", None) is anim:
            dialog._fade_anim = None

    anim.finished.connect(_on_finished)
    dialog._fade_anim = anim
    anim.start()


def reset_dialog_fade(dialog):
    """Reset fade flag on hideEvent so reused dialog instances animate cleanly next open."""
    if dialog is None:
        return
    dialog._faded_in = False
    dialog.setWindowOpacity(1.0)


class ToastNotification(QFrame):
    """Lightweight floating dark toast with slide-in/out and one-shot auto-dismiss."""
    _ACCENTS = {
        "success": ("#36d6c5", "✓"),
        "warning": ("#f59e0b", "!"),
        "error": ("#ef4444", "✕"),
        "info": ("#5798ff", "i"),
    }

    def __init__(self, parent, title, message="", kind="success", duration_ms=2600, on_closed=None):
        super().__init__(parent)
        self._duration_ms = duration_ms
        self._on_closed = on_closed
        self._dismissing = False
        accent, glyph = self._ACCENTS.get(kind, self._ACCENTS["info"])

        self.setFixedWidth(332)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"ToastNotification {{"
            f"  background-color: #0f1c31;"
            f"  border: 1px solid {accent};"
            f"  border-radius: 11px;"
            f"}}"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(14, 11, 14, 10)
        body.setSpacing(10)

        badge = QLabel(glyph)
        badge.setFixedSize(24, 24)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"color: {accent}; background: rgba(255,255,255,0.05);"
            f"border: 1px solid {accent}; border-radius: 12px;"
            f"font-size: 12px; font-weight: 800;"
        )
        body.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet("color: #f4f7ff; font-size: 13px; font-weight: 750; border: none; background: transparent;")
        text_col.addWidget(title_lbl)
        if message:
            msg_lbl = QLabel(message)
            msg_lbl.setWordWrap(True)
            msg_lbl.setStyleSheet("color: #9eb0cc; font-size: 11px; border: none; background: transparent;")
            text_col.addWidget(msg_lbl)
        body.addLayout(text_col, 1)
        outer.addLayout(body)

        accent_bar = QFrame()
        accent_bar.setFixedHeight(2)
        accent_bar.setStyleSheet(f"background: {accent}; border: none; border-bottom-left-radius: 10px; border-bottom-right-radius: 10px;")
        outer.addWidget(accent_bar)

        self.adjustSize()
        self._active_anim = None

    def show_at(self, final_pos):
        start_pos = QPoint(final_pos.x() + 36, final_pos.y())
        self.move(start_pos)
        self.show()
        self.raise_()

        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(160)
        anim.setStartValue(start_pos)
        anim.setEndValue(final_pos)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: (
            setattr(self, "_active_anim", None),
            QTimer.singleShot(self._duration_ms, self.dismiss),
        ))
        self._active_anim = anim
        anim.start()

    def move_smooth(self, target_pos):
        if self._dismissing:
            return
        if self._active_anim is not None and self._active_anim.state() == QAbstractAnimation.State.Running:
            self._active_anim.stop()
        self.move(target_pos)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dismiss()
        super().mousePressEvent(event)

    def dismiss(self):
        if self._dismissing:
            return
        self._dismissing = True
        if self._active_anim is not None and self._active_anim.state() == QAbstractAnimation.State.Running:
            self._active_anim.stop()

        cur_pos = self.pos()
        end_pos = QPoint(cur_pos.x() + 36, cur_pos.y())
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(140)
        anim.setStartValue(cur_pos)
        anim.setEndValue(end_pos)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup():
            self.hide()
            if callable(self._on_closed):
                self._on_closed(self)
            self.deleteLater()

        anim.finished.connect(_cleanup)
        self._active_anim = anim
        anim.start()


class ToastManager:
    """Stacks floating ToastNotifications in the top-right corner of MainWindow."""
    def __init__(self, host_window):
        self._host = host_window
        self._toasts = []
        self._margin_right = 24
        self._margin_top = 22
        self._gap = 10

    def show(self, title, message="", kind="success", duration_ms=2600):
        toast = ToastNotification(
            self._host,
            title=title,
            message=message,
            kind=kind,
            duration_ms=duration_ms,
            on_closed=self._remove,
        )
        self._toasts.append(toast)
        toast.show_at(self._compute_pos(len(self._toasts) - 1, toast))
        return toast

    def _compute_pos(self, index, toast):
        x = max(12, self._host.width() - toast.width() - self._margin_right)
        y = self._margin_top
        for prev in self._toasts[:index]:
            y += prev.height() + self._gap
        return QPoint(x, y)

    def _remove(self, toast):
        if toast in self._toasts:
            self._toasts.remove(toast)
        self.reposition()

    def reposition(self):
        for idx, toast in enumerate(self._toasts):
            toast.move_smooth(self._compute_pos(idx, toast))


def wrap_in_scroll_area(widget, object_name="PageScroll"):
    """Wrap a page or dense container in a resizable QScrollArea so content scrolls cleanly."""
    scroll = QScrollArea()
    scroll.setObjectName(object_name)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setWidget(widget)
    return scroll


def lock_table_layout(
    table,
    fixed_widths,
    stretch_col=None,
    row_height=44,
    min_section_size=60,
    min_height=240,
):
    """
    Harden a QTableWidget/QTableView with stable column widths, locked row heights,
    elided single-line text, and pixel-smooth scrolling.

    Args:
        table: QTableWidget or QTableView instance.
        fixed_widths: dict mapping column index -> fixed pixel width.
        stretch_col: Optional single column index set to ResizeMode.Stretch (at most one).
        row_height: Fixed row height in pixels (must exceed tallest embedded cell widget).
        min_section_size: Minimum header section width so columns never collapse to zero.
        min_height: Minimum table viewport height in pixels.
    """
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setMinimumSectionSize(min_section_size)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)

    col_count = table.model().columnCount() if table.model() is not None else 0
    for col in range(col_count):
        if stretch_col is not None and col == stretch_col:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        else:
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            if col in fixed_widths:
                table.setColumnWidth(col, fixed_widths[col])

    v_header = table.verticalHeader()
    v_header.setVisible(False)
    v_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    v_header.setDefaultSectionSize(row_height)
    v_header.setMinimumSectionSize(row_height)

    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    table.setMinimumHeight(min_height)


def make_cell_widget_container(*widgets, margins=(6, 4, 6, 4), spacing=6, alignment=Qt.AlignmentFlag.AlignCenter):
    """Wrap cell widget(s) in a transparent QWidget with QHBoxLayout so they stay centered and unclipped."""
    container = QWidget()
    container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    container.setStyleSheet("background: transparent; border: none;")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    layout.setAlignment(alignment)
    for w in widgets:
        layout.addWidget(w)
    return container


@contextmanager
def batch_table_update(table):
    """Safely disable repaints, signals, and sorting while populating a QTableWidget."""
    prev_sorting = table.isSortingEnabled()
    prev_updates = table.updatesEnabled()
    prev_blocked = table.blockSignals(True)
    table.setSortingEnabled(False)
    table.setUpdatesEnabled(False)
    try:
        yield
    finally:
        table.setSortingEnabled(prev_sorting)
        table.blockSignals(prev_blocked)
        table.setUpdatesEnabled(prev_updates)


def make_status_badge(status_text, height=26):
    """Create a compact status badge styled via static QSS properties (no per-row setStyleSheet)."""
    badge = QLabel(status_text)
    badge.setObjectName("StatusBadge")
    badge.setProperty("status", status_text)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setFixedHeight(height)
    badge.setMinimumWidth(88)
    badge.setMaximumWidth(104)
    return badge


def make_table_item(value, align=None, tooltip=None):
    """Create a QTableWidgetItem with optional alignment and full-text tooltip for elided cells."""
    text = str(value)
    item = QTableWidgetItem(text)
    item.setToolTip(tooltip if tooltip is not None else text)
    if align is not None:
        item.setTextAlignment(align)
    return item


class Native3DVenueCanvas(QWidget):
    """Zero-dependency native PySide6 3D-perspective rotatable seating hall fallback."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(460, 340)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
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
        legend_rect = self.rect().adjusted(14, h - 34, -14, -8)
        painter.drawText(
            legend_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            "Drag to rotate  •  Gold: VIP Avail | Purple: VIP Booked | Teal: Gen Avail | Blue: Gen Booked",
        )


class Venue3DWidget(QWidget):
    """Embeds interactive Plotly 3D Hall via a persistent offline HTML shell + Plotly.react."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.last_report = None
        self._last_sig = "UNSET"
        self._shell_started = False
        self._shell_loaded = False
        self._pending_json = None
        self.show_restaurants = True
        self.renderer_mode = "auto"
        self.setMinimumSize(460, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.native = Native3DVenueCanvas()
        self.stack.addWidget(self.native)

        if HAS_WEBENGINE and HAS_PLOTLY:
            self.web = QWebEngineView()
            self.web.setMinimumSize(460, 340)
            self.web.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.web.page().setBackgroundColor(QColor("#0b1322"))
            self.web.loadFinished.connect(self._on_shell_loaded)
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
            bar.setContentsMargins(0, 0, 0, 0)
            bar.addStretch()
            self.mode_btn = QPushButton("Switch to Native 3D")
            self.mode_btn.setObjectName("SecondaryButton")
            self.mode_btn.setStyleSheet("padding: 5px 12px; font-size: 11px;")
            self.mode_btn.setMinimumHeight(28)
            self.mode_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            self.mode_btn.setCursor(Qt.PointingHandCursor)
            self.mode_btn.clicked.connect(self.toggle_mode)
            bar.addWidget(self.mode_btn)
            layout.addLayout(bar)

    def _ensure_shell_loaded(self):
        if self.web is None or self._shell_started:
            return
        self._shell_started = True
        try:
            js_path = get_plotly_js_path()
            js_uri = QUrl.fromLocalFile(str(js_path)).toString()
            base_url = QUrl.fromLocalFile(str(js_path.parent) + "/")
            shell_html = get_plotly_shell_html(js_uri)
            self.web.setHtml(shell_html, base_url)
        except Exception:
            self._shell_started = False
            self.use_web = False
            self.stack.setCurrentWidget(self.native)

    def _on_shell_loaded(self, ok):
        if not ok:
            self._shell_loaded = False
            self.use_web = False
            self.stack.setCurrentWidget(self.native)
            if hasattr(self, "mode_btn"):
                self.mode_btn.setText("Switch to Plotly 3D")
            return
        self._shell_loaded = True
        if self._pending_json is not None:
            payload = self._pending_json
            self._pending_json = None
            self.web.page().runJavaScript(f"window.updateVenueScene({payload});")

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

    def apply_display_settings(self, mode="auto", show_restaurants=True):
        mode = "native" if str(mode).lower() == "native" else "auto"
        show_restaurants = bool(show_restaurants)
        changed = (mode != self.renderer_mode) or (show_restaurants != self.show_restaurants)
        self.renderer_mode = mode
        self.show_restaurants = show_restaurants
        if self.web is not None:
            want_web = (mode == "auto")
            self.use_web = want_web
            self.stack.setCurrentWidget(self.web if want_web else self.native)
            if hasattr(self, "mode_btn"):
                self.mode_btn.setText("Switch to Native 3D" if want_web else "Switch to Plotly 3D")
        if changed and self.last_report is not None:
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
            self.show_restaurants,
        )

    def update_venue(self, report, force=False):
        self.last_report = report
        sig = self._report_signature(report)
        if not force and sig == self._last_sig:
            return
        self._last_sig = sig
        self.native.set_report(report)
        if self.web is not None and self.use_web:
            payload_json = build_3d_venue_payload_json(report, show_restaurants=self.show_restaurants)
            self._ensure_shell_loaded()
            if self._shell_loaded:
                self.web.page().runJavaScript(f"window.updateVenueScene({payload_json});")
            else:
                self._pending_json = payload_json


class MetricCard(QFrame):
    def __init__(self, label, value, hint, accent):
        super().__init__()
        self.setObjectName("MetricCard")
        self.setProperty("accent", accent)
        self.setMinimumSize(190, 142)
        self.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 15)
        layout.setSpacing(6)

        self.label = QLabel(label.upper())
        self.label.setObjectName("MetricLabel")
        self.label.setWordWrap(True)

        self.value = QLabel(value)
        self.value.setObjectName("MetricValue")

        self.hint = QLabel(hint)
        self.hint.setObjectName("MetricHint")
        self.hint.setWordWrap(True)

        layout.addWidget(self.label)
        layout.addSpacing(4)
        layout.addWidget(self.value)
        layout.addStretch()
        layout.addWidget(self.hint)
    def set_value(self, value):
        prev_anim = getattr(self.value, "_kpi_anim", None)
        if prev_anim is not None and prev_anim.state() == QAbstractAnimation.State.Running:
            prev_anim.stop()
        self.value._kpi_current = 0.0
        self.value.setText(str(value))

    def animate_value(self, target_value, fmt="{:,.0f}", duration=220):
        animate_kpi_value(self.value, target_value, fmt=fmt, duration=duration)


class DashboardPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        self.event_ids = {}
        self._dirty = True
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 22)
        root.setSpacing(18)

        top = QHBoxLayout()
        top.setSpacing(14)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        eyebrow = QLabel("OVERVIEW  /  CONTROL CENTER")
        eyebrow.setObjectName("Muted")
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel("A live snapshot of your event operations and ticket sales.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(subtitle)
        top.addLayout(heading, 1)

        self.event_combo = QComboBox()
        style_combobox_popup(self.event_combo)
        self.event_combo.setMinimumWidth(290)
        self.event_combo.setMaximumWidth(460)
        self.event_combo.setMinimumHeight(46)
        self.event_combo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.event_combo.setCursor(Qt.PointingHandCursor)
        self.event_combo.currentIndexChanged.connect(self.on_event_changed)
        add_shadow(self.event_combo, blur=18, y=5, alpha=120)
        top.addWidget(self.event_combo, 0, Qt.AlignVCenter)

        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setMinimumHeight(44)
        refresh.setMinimumWidth(116)
        refresh.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(lambda: self.refresh_all(force=True))
        top.addWidget(refresh, 0, Qt.AlignVCenter)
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
            grid.setColumnStretch(col, 1)
        root.addLayout(grid)

        lower = QHBoxLayout()
        lower.setSpacing(16)

        overview = QFrame()
        overview.setObjectName("Panel")
        overview.setMinimumWidth(520)
        overview.setMinimumHeight(420)
        overview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        overview_outer = QVBoxLayout(overview)
        overview_outer.setContentsMargins(16, 14, 16, 14)
        overview_tabs = QTabWidget()
        overview_tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        overview_tabs.setStyleSheet(
            "QTabWidget::pane { border: 0; background: transparent; }"
            "QTabBar::tab { background: #15243d; color: #9eacc4; padding: 8px 16px; border-radius: 8px; margin-right: 6px; font-weight: 700; }"
            "QTabBar::tab:selected { background: #19566d; color: #ffffff; border: 1px solid #36d6c5; }"
        )

        self.venue_3d = Venue3DWidget()
        overview_tabs.addTab(self.venue_3d, "3D Venue Hall")

        perf_tab = QWidget()
        overview_layout = QVBoxLayout(perf_tab)
        overview_layout.setContentsMargins(8, 12, 8, 8)
        overview_layout.setSpacing(12)

        overview_header = QHBoxLayout()
        section = QLabel("Event performance")
        section.setObjectName("SectionTitle")
        self.status_pill = QLabel("LIVE OVERVIEW")
        self.status_pill.setObjectName("Pill")
        self.status_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        overview_header.addWidget(section)
        overview_header.addStretch()
        overview_header.addWidget(self.status_pill)
        overview_layout.addLayout(overview_header)

        self.event_name = QLabel("Select an event to view its performance")
        self.event_name.setStyleSheet("font-size:20px;font-weight:800;color:#f3f7ff;")
        self.event_name.setWordWrap(True)
        self.event_meta = QLabel("Event details will appear here.")
        self.event_meta.setObjectName("Subtitle")
        self.event_meta.setWordWrap(True)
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
            box.setMinimumHeight(74)
            box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(14, 12, 14, 12)
            box_layout.setSpacing(8)
            label.setStyleSheet("color:#d6e2f5;font-size:13px;font-weight:700;border:0;background:transparent;")
            label.setWordWrap(True)
            box_layout.addWidget(label)
            box_layout.addWidget(bar)
            overview_layout.addWidget(box)

        overview_layout.addStretch()
        overview_tabs.addTab(perf_tab, "Capacity Breakdown")
        overview_outer.addWidget(overview_tabs)
        lower.addWidget(overview, 3)

        actions = QFrame()
        actions.setObjectName("Panel")
        actions.setMinimumWidth(260)
        actions.setMaximumWidth(420)
        actions.setMinimumHeight(320)
        actions.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        add_shadow(actions, blur=28, y=9, alpha=145)
        actions_layout = QVBoxLayout(actions)
        actions_layout.setContentsMargins(20, 20, 20, 20)
        actions_layout.setSpacing(11)
        actions_title = QLabel("Quick actions")
        actions_title.setObjectName("SectionTitle")
        actions_layout.addWidget(actions_title)
        actions_hint = QLabel("Jump straight into the tools you use most.")
        actions_hint.setObjectName("Subtitle")
        actions_hint.setWordWrap(True)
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
            btn.setMinimumHeight(44)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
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

    def mark_dirty(self):
        self._dirty = True

    def refresh_all(self, silent=False, force=False):
        if not force and not self._dirty:
            return
        self._dirty = False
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
            self.load_report(silent=silent, force_3d=force)
        except Exception as error:
            self.event_combo.blockSignals(False)
            if not silent:
                QMessageBox.critical(self, "Dashboard error", str(error))

    def on_event_changed(self, index):
        if index >= 0:
            self.main_win.selected_event_id = self.event_combo.currentData()
            self.load_report()

    def load_report(self, silent=False, force_3d=False):
        event_id = self.main_win.selected_event_id
        if event_id is None:
            self.cards["active"].set_value("0")
            self.cards["revenue"].set_value(f"{self.main_win.currency_symbol}0.00")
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
            self.cards["active"].animate_value(int(active), fmt="{:,.0f}")
            self.cards["revenue"].animate_value(float(report["revenue_usd"]), fmt=f"{self.main_win.currency_symbol}{{:,.2f}}")
            self.cards["used"].animate_value(int(report["used_tickets"]), fmt="{:,.0f}")
            self.cards["remaining"].animate_value(int(report["remaining_tickets"]), fmt="{:,.0f}")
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
            animate_progress_bar(self.general_bar, round((general / general_cap) * 100) if general_cap else 0)

            self.vip_value.setText(
                f"VIP             —   {vip:,} active     •     {report['ticket_types']['VIP_REMAINING']:,} available"
            )
            animate_progress_bar(self.vip_bar, round((vip / vip_cap) * 100) if vip_cap else 0)
            self.venue_3d.update_venue(report, force=force_3d)
        except Exception as error:
            if not silent:
                QMessageBox.critical(self, "Report error", str(error))


class EventDialog(QDialog):
    """Create or edit an event using the existing database API."""
    def __init__(self, parent=None, event=None):
        super().__init__(parent)
        self.event_data = event
        self.setWindowTitle("Edit Event" if event else "Create New Event")
        self.setMinimumSize(520, 540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Edit event details" if event else "Create an event")
        title.setStyleSheet("font-size:22px;font-weight:800;color:#f4f7ff;")
        subtitle = QLabel("Enter the event information and ticket pricing.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setContentsMargins(4, 4, 8, 4)
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(14)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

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
        main_win = getattr(parent, "main_win", None)
        sym = getattr(main_win, "currency_symbol", "$") if main_win else "$"
        if not event and main_win is not None:
            def_venue = str(main_win.settings.get("default_venue", "")).strip()
            def_city = str(main_win.settings.get("default_city", "")).strip()
            if def_venue and def_city:
                self.venue_input.setText(f"{def_venue}, {def_city}")
            elif def_venue or def_city:
                self.venue_input.setText(def_venue or def_city)
        self.general_price_input.setPrefix(f"{sym} ")
        self.general_price_input.setValue(25.00)
        self.vip_price_input = QDoubleSpinBox()
        self.vip_price_input.setRange(0, 1_000_000)
        self.vip_price_input.setDecimals(2)
        self.vip_price_input.setPrefix(f"{sym} ")
        self.vip_price_input.setValue(60.00)

        for field in (
            self.title_input, self.venue_input, self.start_input,
            self.capacity_input, self.vip_capacity_input,
            self.general_price_input, self.vip_price_input,
        ):
            field.setMinimumHeight(40)
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        form.addRow("Event name", self.title_input)
        form.addRow("Venue", self.venue_input)
        form.addRow("Start date & time", self.start_input)
        form.addRow("Total capacity", self.capacity_input)
        form.addRow("VIP capacity", self.vip_capacity_input)
        form.addRow("General ticket price", self.general_price_input)
        form.addRow("VIP ticket price", self.vip_price_input)
        layout.addWidget(wrap_in_scroll_area(form_host, "DialogScroll"), 1)

        note = QLabel("VIP capacity must not exceed 10% of total capacity.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setMinimumSize(108, 42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Event")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setMinimumSize(130, 42)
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

    def showEvent(self, event):
        super().showEvent(event)
        fade_in_dialog(self, duration=120)

    def hideEvent(self, event):
        reset_dialog_fade(self)
        super().hideEvent(event)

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
        root.setContentsMargins(30, 24, 30, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        eyebrow = QLabel("EVENTLY  /  WORKSPACE")
        eyebrow.setObjectName("Muted")
        title = QLabel("Events Management")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Create, organize and maintain all your events in one place.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(subtitle)
        header.addLayout(heading, 1)

        self.add_button = QPushButton("＋  Create Event")
        self.add_button.setObjectName("PrimaryButton")
        self.add_button.setMinimumSize(156, 44)
        self.add_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.add_button.setCursor(Qt.PointingHandCursor)
        self.add_button.clicked.connect(self.add_event)
        header.addWidget(self.add_button, 0, Qt.AlignVCenter)
        root.addLayout(header)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by event name or venue...")
        self.search.setClearButtonEnabled(True)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(lambda: self.filter_rows(self.search.text()))
        self.search.textChanged.connect(lambda _t: self._search_timer.start())
        self.search.setMinimumWidth(260)
        self.search.setMaximumWidth(420)
        self.search.setMinimumHeight(42)
        self.search.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        toolbar.addWidget(self.search, 1)
        toolbar.addStretch()
        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setMinimumSize(116, 42)
        refresh.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_events)
        toolbar.addWidget(refresh)
        root.addLayout(toolbar)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumHeight(460)
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        add_shadow(panel, blur=28, y=9, alpha=145)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)

        table_heading = QHBoxLayout()
        label = QLabel("All events")
        label.setObjectName("SectionTitle")
        self.count_label = QLabel("0 EVENTS")
        self.count_label.setObjectName("Pill")
        self.count_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        table_heading.addWidget(label)
        table_heading.addStretch()
        table_heading.addWidget(self.count_label)
        panel_layout.addLayout(table_heading)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["ID", "EVENT NAME", "VENUE", "DATE & TIME", "CAPACITY", "VIP CAP", "GENERAL", "VIP"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        lock_table_layout(
            self.table,
            fixed_widths={
                0: 62,
                2: 185,
                3: 162,
                4: 96,
                5: 88,
                6: 96,
                7: 96,
            },
            stretch_col=1,
            row_height=44,
            min_section_size=62,
            min_height=340,
        )
        self.table.doubleClicked.connect(self.edit_event)
        panel_layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.edit_button = QPushButton("✎  Edit Selected")
        self.edit_button.setObjectName("SecondaryButton")
        self.edit_button.setMinimumSize(148, 42)
        self.edit_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.edit_button.setCursor(Qt.PointingHandCursor)
        self.edit_button.clicked.connect(self.edit_event)

        self.delete_button = QPushButton("⌫  Delete Selected")
        self.delete_button.setObjectName("SecondaryButton")
        self.delete_button.setMinimumSize(160, 42)
        self.delete_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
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
            with batch_table_update(self.table):
                self.table.setRowCount(len(events))
                for row, event in enumerate(events):
                    values = [
                        event["event_id"],
                        event["title"],
                        event["venue"],
                        event["start_at"],
                        f'{event["capacity"]:,}',
                        f'{event["vip_capacity"]:,}',
                        f'{self.main_win.currency_symbol}{event["general_price_cents"] / 100:.2f}',
                        f'{self.main_win.currency_symbol}{event["vip_price_cents"] / 100:.2f}',
                    ]
                    for col, value in enumerate(values):
                        align = (
                            Qt.AlignmentFlag.AlignCenter
                            if col in (0, 3, 4, 5, 6, 7)
                            else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                        )
                        item = make_table_item(value, align=align)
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
        with batch_table_update(self.table):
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
                self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
                self.main_win.notify("Event created", f"Event #{new_id} added successfully.", kind="success")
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
                self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
                self.main_win.notify("Event updated", "Changes saved to database.", kind="success")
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
        if self.main_win.settings.get("confirm_before_delete", True):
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
            self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
            self.main_win.notify("Event deleted", "Event and linked tickets removed.", kind="warning")
        except Exception as error:
            QMessageBox.critical(self, "Could not delete event", str(error))


class TicketPurchaseDialog(QDialog):
    def __init__(self, parent=None, event_report=None):
        super().__init__(parent)
        self.setWindowTitle("Issue New Ticket")
        self.setMinimumSize(500, 420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("Issue a new ticket")
        title.setStyleSheet("font-size:22px;font-weight:800;color:#f4f7ff;")
        subtitle = QLabel("Enter attendee details and choose a ticket category.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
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
            eb_label.setWordWrap(True)
            layout.addWidget(eb_label)

        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setContentsMargins(4, 4, 8, 4)
        form.setVerticalSpacing(13)
        form.setHorizontalSpacing(14)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Attendee full name")
        self.name_input.setMinimumHeight(40)
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("name@example.com")
        self.email_input.setMinimumHeight(40)
        self.type_input = QComboBox()
        style_combobox_popup(self.type_input)
        self.type_input.setMinimumWidth(220)
        self.type_input.setMinimumHeight(42)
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
        layout.addWidget(wrap_in_scroll_area(form_host, "DialogScroll"), 1)

        note = QLabel("Max 4 active tickets per attendee per event. Existing email reuses attendee record.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setMinimumSize(108, 42)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        create_btn = QPushButton("Create Ticket")
        create_btn.setObjectName("PrimaryButton")
        create_btn.setMinimumSize(140, 42)
        create_btn.setCursor(Qt.PointingHandCursor)
        create_btn.clicked.connect(self.validate_form)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(create_btn)
        layout.addLayout(btn_row)

    def showEvent(self, event):
        super().showEvent(event)
        fade_in_dialog(self, duration=120)

    def hideEvent(self, event):
        reset_dialog_fade(self)
        super().hideEvent(event)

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
        self.setMinimumSize(540, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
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
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setVerticalSpacing(10)
        grid.setHorizontalSpacing(16)
        for label, value in fields:
            value_label = QLabel(str(value))
            value_label.setWordWrap(True)
            value_label.setStyleSheet("color:#f0f5ff;font-weight:650;")
            grid.addRow(label, value_label)
        layout.addWidget(wrap_in_scroll_area(panel, "DialogScroll"), 1)

        close = QPushButton("Close")
        close.setObjectName("SecondaryButton")
        close.setMinimumSize(110, 42)
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignRight)

    def showEvent(self, event):
        super().showEvent(event)
        fade_in_dialog(self, duration=120)

    def hideEvent(self, event):
        reset_dialog_fade(self)
        super().hideEvent(event)


class TicketsPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        eyebrow = QLabel("EVENTLY  /  SALES & ADMISSIONS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Ticket Management")
        title.setObjectName("PageTitle")
        self.event_subtitle = QLabel("Select an event from the Dashboard to manage its tickets.")
        self.event_subtitle.setObjectName("Subtitle")
        self.event_subtitle.setWordWrap(True)
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.event_subtitle)
        header.addLayout(heading, 1)

        self.create_button = QPushButton("＋  Issue Ticket")
        self.create_button.setObjectName("PrimaryButton")
        self.create_button.setMinimumSize(152, 44)
        self.create_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.create_button.setCursor(Qt.PointingHandCursor)
        self.create_button.clicked.connect(self.issue_ticket)
        header.addWidget(self.create_button, 0, Qt.AlignVCenter)
        root.addLayout(header)

        self.metrics = {}
        metric_row = QGridLayout()
        metric_row.setHorizontalSpacing(15)
        metric_row.setVerticalSpacing(15)
        for col, (key, label, accent) in enumerate([
            ("all", "TOTAL TICKETS", "blue"),
            ("VALID", "VALID", "teal"),
            ("USED", "CHECKED IN", "violet"),
            ("CANCELLED", "CANCELLED", "orange"),
        ]):
            card = MetricCard(label, "0", "For selected event", accent)
            self.metrics[key] = card
            metric_row.addWidget(card, 0, col)
            metric_row.setColumnStretch(col, 1)
        root.addLayout(metric_row)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(12)
        self.filter_combo = QComboBox()
        style_combobox_popup(self.filter_combo)
        self.filter_combo.addItem("All tickets", "ALL")
        self.filter_combo.addItem("Valid", "VALID")
        self.filter_combo.addItem("Used / checked in", "USED")
        self.filter_combo.addItem("Cancelled", "CANCELLED")
        self.filter_combo.currentIndexChanged.connect(self.apply_filters)
        self.filter_combo.setMinimumWidth(190)
        self.filter_combo.setMaximumWidth(230)
        self.filter_combo.setMinimumHeight(42)
        self.filter_combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        toolbar.addWidget(self.filter_combo)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search code, attendee name, email, or ID...")
        self.search_input.setClearButtonEnabled(True)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self.apply_filters)
        self.search_input.textChanged.connect(lambda _t: self._search_timer.start())
        self.search_input.setMinimumWidth(240)
        self.search_input.setMaximumWidth(400)
        self.search_input.setMinimumHeight(42)
        self.search_input.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        toolbar.addWidget(self.search_input, 1)
        toolbar.addStretch()

        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setMinimumSize(116, 42)
        refresh.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_tickets)
        toolbar.addWidget(refresh)
        root.addLayout(toolbar)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumHeight(400)
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        add_shadow(panel, blur=28, y=9, alpha=145)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)
        panel_layout.setSpacing(12)

        table_header = QHBoxLayout()
        section = QLabel("Ticket register")
        section.setObjectName("SectionTitle")
        self.result_count = QLabel("0 RECORDS")
        self.result_count.setObjectName("Pill")
        self.result_count.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        table_header.addWidget(section)
        table_header.addStretch()
        table_header.addWidget(self.result_count)
        panel_layout.addLayout(table_header)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["ID", "TICKET CODE", "ATTENDEE", "EMAIL", "TYPE", "STATUS", "DISCOUNT", "FINAL PRICE"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        lock_table_layout(
            self.table,
            fixed_widths={
                0: 62,
                1: 132,
                3: 205,
                4: 96,
                5: 120,
                6: 90,
                7: 108,
            },
            stretch_col=2,
            row_height=46,
            min_section_size=62,
            min_height=290,
        )
        self.table.doubleClicked.connect(self.show_details)
        panel_layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.details_button = QPushButton("View Details")
        self.details_button.setObjectName("SecondaryButton")
        self.details_button.setMinimumSize(134, 42)
        self.details_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.details_button.setCursor(Qt.PointingHandCursor)
        self.details_button.clicked.connect(self.show_details)

        self.cancel_button = QPushButton("Cancel Ticket")
        self.cancel_button.setObjectName("SecondaryButton")
        self.cancel_button.setMinimumSize(134, 42)
        self.cancel_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.cancel_button.setCursor(Qt.PointingHandCursor)
        self.cancel_button.setStyleSheet("QPushButton { color:#ff9b9b; }")
        self.cancel_button.clicked.connect(self.cancel_selected)

        self.checkin_button = QPushButton("✓  Check In")
        self.checkin_button.setObjectName("PrimaryButton")
        self.checkin_button.setMinimumSize(140, 42)
        self.checkin_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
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
                self.metrics[key].animate_value(int(value), fmt="{:,.0f}")
            self.apply_filters()
        except Exception as error:
            QMessageBox.critical(self, "Tickets error", str(error))

    def apply_filters(self, *_):
        status = self.filter_combo.currentData()
        query = self.search_input.text().strip().casefold()
        filtered = []
        for ticket in self.tickets_cache:
            if status != "ALL" and ticket["status"] != status:
                continue
            if query:
                searchable = " ".join([
                    str(ticket["ticket_code"]),
                    str(ticket["attendee_id"]),
                    str(ticket.get("full_name", "")),
                    str(ticket.get("email", "")),
                ]).casefold()
                if query not in searchable:
                    continue
            filtered.append(ticket)

        with batch_table_update(self.table):
            self.table.setRowCount(len(filtered))
            for row, ticket in enumerate(filtered):
                values = [
                    ticket["ticket_id"],
                    ticket["ticket_code"],
                    ticket.get("full_name", f"Attendee #{ticket['attendee_id']}"),
                    ticket.get("email", "—"),
                    ticket["ticket_type"],
                    ticket["status"],
                    f'{ticket["discount_percent"]}%',
                    f'{self.main_win.currency_symbol}{ticket["final_price_cents"] / 100:.2f}',
                ]
                for col, value in enumerate(values):
                    if col == 5:
                        badge = make_status_badge(str(value), height=26)
                        self.table.setCellWidget(row, col, make_cell_widget_container(badge))
                        continue
                    align = (
                        Qt.AlignmentFlag.AlignCenter
                        if col in (0, 1, 4, 6, 7)
                        else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                    )
                    item = make_table_item(value, align=align)
                    if col == 0:
                        item.setData(Qt.UserRole, ticket["ticket_id"])
                    self.table.setItem(row, col, item)
        self.result_count.setText(f"{len(filtered)} RECORDS")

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
            sym = self.main_win.currency_symbol
            self.refresh_tickets()
            self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
            self.main_win.notify("Ticket issued", f"{details['ticket_code']} • {sym}{details['final_price_cents'] / 100:.2f}", kind="success")
            if self.main_win.settings.get("auto_open_ticket_after_purchase", False):
                TicketDetailsDialog(details, self).exec()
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
        if self.main_win.settings.get("confirm_before_delete", True):
            answer = QMessageBox.question(
                self, "Cancel ticket", "Are you sure you want to cancel this ticket?",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel
            )
            if answer != QMessageBox.Yes:
                return
        try:
            cancel_ticket(ticket_id)
            self.refresh_tickets()
            self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
            self.main_win.notify("Ticket cancelled", f"Ticket #{ticket_id} marked cancelled.", kind="warning")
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
            self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(force=False)
            self.main_win.notify("Check-in complete", f"{ticket['ticket_code']} admitted.", kind="success")
        except Exception as error:
            QMessageBox.critical(self, "Check-in failed", str(error))


class CheckInPage(QWidget):
    def __init__(self, parent_window):
        super().__init__()
        self.main_win = parent_window
        self.session_logs = []

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        eyebrow = QLabel("EVENTLY  /  GATE & ADMISSIONS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Check-in Gate")
        title.setObjectName("PageTitle")
        self.subtitle = QLabel("Scan or enter a ticket code to verify eligibility and admit attendees.")
        self.subtitle.setObjectName("Subtitle")
        self.subtitle.setWordWrap(True)
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading, 1)

        refresh = QPushButton("↻  Refresh Queue")
        refresh.setObjectName("SecondaryButton")
        refresh.setMinimumSize(152, 44)
        refresh.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_page)
        header.addWidget(refresh, 0, Qt.AlignVCenter)
        root.addLayout(header)

        # Top split: Scanner / Lookup on left, Live Preview Card on right
        top_split = QHBoxLayout()
        top_split.setSpacing(16)

        scanner_panel = QFrame()
        scanner_panel.setObjectName("Panel")
        scanner_panel.setMinimumSize(360, 236)
        scanner_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        add_shadow(scanner_panel, blur=26, y=8, alpha=145)
        s_layout = QVBoxLayout(scanner_panel)
        s_layout.setContentsMargins(20, 18, 20, 18)
        s_layout.setSpacing(12)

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
        self.code_input.setMinimumHeight(42)
        self.code_input.returnPressed.connect(self.verify_and_checkin)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(200)
        self._preview_timer.timeout.connect(lambda: self.preview_code(self.code_input.text()))
        self.code_input.textChanged.connect(lambda _t: self._preview_timer.start())
        s_layout.addWidget(self.code_input)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.lookup_btn = QPushButton("Verify Code")
        self.lookup_btn.setObjectName("SecondaryButton")
        self.lookup_btn.setMinimumHeight(42)
        self.lookup_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.lookup_btn.setCursor(Qt.PointingHandCursor)
        self.lookup_btn.clicked.connect(self.lookup_code)

        self.admit_btn = QPushButton("✓  Check In Now")
        self.admit_btn.setObjectName("PrimaryButton")
        self.admit_btn.setMinimumHeight(42)
        self.admit_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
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
        preview_panel.setMinimumSize(420, 236)
        preview_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        add_shadow(preview_panel, blur=26, y=8, alpha=145)
        p_layout = QVBoxLayout(preview_panel)
        p_layout.setContentsMargins(20, 18, 20, 18)
        p_layout.setSpacing(10)

        p_header = QHBoxLayout()
        p_title = QLabel("Ticket Pass Preview")
        p_title.setObjectName("SectionTitle")
        self.preview_status = QLabel("WAITING")
        self.preview_status.setObjectName("Pill")
        self.preview_status.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        p_header.addWidget(p_title)
        p_header.addStretch()
        p_header.addWidget(self.preview_status)
        p_layout.addLayout(p_header)

        self.preview_attendee = QLabel("No ticket loaded")
        self.preview_attendee.setStyleSheet("font-size:20px;font-weight:800;color:#f4f7ff;")
        self.preview_attendee.setWordWrap(True)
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
        queue_panel.setMinimumSize(460, 320)
        queue_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        add_shadow(queue_panel, blur=26, y=8, alpha=145)
        q_layout = QVBoxLayout(queue_panel)
        q_layout.setContentsMargins(16, 16, 16, 16)
        q_layout.setSpacing(10)

        q_header = QHBoxLayout()
        q_title = QLabel("Valid tickets ready for check-in")
        q_title.setObjectName("SectionTitle")
        self.queue_count = QLabel("0 VALID")
        self.queue_count.setObjectName("Pill")
        self.queue_count.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        q_header.addWidget(q_title)
        q_header.addStretch()
        q_header.addWidget(self.queue_count)
        q_layout.addLayout(q_header)

        self.queue_table = QTableWidget(0, 4)
        self.queue_table.setHorizontalHeaderLabels(["TICKET CODE", "ATTENDEE", "EMAIL", "TYPE"])
        self.queue_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.queue_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.queue_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.queue_table.setAlternatingRowColors(True)
        lock_table_layout(
            self.queue_table,
            fixed_widths={
                0: 130,
                2: 195,
                3: 92,
            },
            stretch_col=1,
            row_height=44,
            min_section_size=70,
            min_height=240,
        )
        self.queue_table.clicked.connect(self.select_from_queue)
        self.queue_table.doubleClicked.connect(self.checkin_from_queue)
        q_layout.addWidget(self.queue_table, 1)
        bottom_split.addWidget(queue_panel, 3)

        log_panel = QFrame()
        log_panel.setObjectName("Panel")
        log_panel.setMinimumSize(320, 320)
        log_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        add_shadow(log_panel, blur=26, y=8, alpha=145)
        l_layout = QVBoxLayout(log_panel)
        l_layout.setContentsMargins(16, 16, 16, 16)
        l_layout.setSpacing(10)
        l_title = QLabel("Recent gate activity")
        l_title.setObjectName("SectionTitle")
        l_layout.addWidget(l_title)

        self.log_table = QTableWidget(0, 3)
        self.log_table.setHorizontalHeaderLabels(["TIME", "CODE", "RESULT"])
        self.log_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.log_table.setAlternatingRowColors(True)
        lock_table_layout(
            self.log_table,
            fixed_widths={
                0: 84,
                1: 122,
            },
            stretch_col=2,
            row_height=42,
            min_section_size=70,
            min_height=240,
        )
        l_layout.addWidget(self.log_table, 1)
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
            with batch_table_update(self.queue_table):
                self.queue_table.setRowCount(len(tickets))
                for row, ticket in enumerate(tickets):
                    vals = [
                        ticket["ticket_code"],
                        ticket.get("full_name", f"Attendee #{ticket['attendee_id']}"),
                        ticket.get("email", "—"),
                        ticket["ticket_type"],
                    ]
                    for col, val in enumerate(vals):
                        align = (
                            Qt.AlignmentFlag.AlignCenter
                            if col in (0, 3)
                            else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                        )
                        self.queue_table.setItem(row, col, make_table_item(val, align=align))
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
        with batch_table_update(self.log_table):
            self.log_table.insertRow(0)
            for col, val in enumerate((now, code, result)):
                align = (
                    Qt.AlignmentFlag.AlignCenter
                    if col in (0, 1)
                    else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                item = make_table_item(val, align=align)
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
            if self.main_win.settings.get("scan_sound_enabled", True):
                try:
                    QApplication.beep()
                except Exception:
                    pass
            if self.main_win.settings.get("checkin_autofocus", True):
                self.code_input.setFocus()
            self.refresh_page()
            self.main_win.dashboard.mark_dirty(); self.main_win.dashboard.refresh_all(silent=True, force=False)
            self.main_win.notify("Attendee checked in", f"{updated['full_name']} ({updated['ticket_type']})", kind="success")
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
        root.setContentsMargins(30, 24, 30, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        eyebrow = QLabel("EVENTLY  /  ANALYTICS")
        eyebrow.setObjectName("Muted")
        title = QLabel("Reports & Analytics")
        title.setObjectName("PageTitle")
        self.subtitle = QLabel("Detailed revenue, capacity utilization, and attendance metrics.")
        self.subtitle.setObjectName("Subtitle")
        self.subtitle.setWordWrap(True)
        heading.addWidget(eyebrow)
        heading.addWidget(title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading, 1)

        self.export_btn = QPushButton("↓  Export CSV")
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.setMinimumSize(136, 44)
        self.export_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.export_btn.setCursor(Qt.PointingHandCursor)
        self.export_btn.clicked.connect(self.export_csv)
        header.addWidget(self.export_btn, 0, Qt.AlignVCenter)

        refresh = QPushButton("↻  Refresh")
        refresh.setObjectName("SecondaryButton")
        refresh.setMinimumSize(116, 44)
        refresh.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        refresh.setCursor(Qt.PointingHandCursor)
        refresh.clicked.connect(self.refresh_report)
        header.addWidget(refresh, 0, Qt.AlignVCenter)
        root.addLayout(header)

        self.cards = {}
        kpi_row = QGridLayout()
        kpi_row.setHorizontalSpacing(15)
        kpi_row.setVerticalSpacing(15)
        for col, (key, label, accent) in enumerate([
            ("issued", "TOTAL ISSUED", "blue"),
            ("active", "ACTIVE TICKETS", "teal"),
            ("attendance", "ATTENDANCE RATE", "violet"),
            ("revenue", "TOTAL REVENUE", "orange"),
        ]):
            card = MetricCard(label, "0", "Selected event", accent)
            self.cards[key] = card
            kpi_row.addWidget(card, 0, col)
            kpi_row.setColumnStretch(col, 1)
        root.addLayout(kpi_row)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumHeight(290)
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        add_shadow(panel, blur=28, y=9, alpha=145)
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(20, 18, 20, 18)
        p_layout.setSpacing(14)

        p_header = QHBoxLayout()
        p_title = QLabel("Ticket Tier Breakdown")
        p_title.setObjectName("SectionTitle")
        self.eb_pill = QLabel("EARLY BIRD: 0")
        self.eb_pill.setObjectName("Pill")
        self.eb_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        p_header.addWidget(p_title)
        p_header.addStretch()
        p_header.addWidget(self.eb_pill)
        p_layout.addLayout(p_header)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["TIER", "CAPACITY", "ISSUED", "VALID", "USED", "CANCELLED", "REMAINING", "REVENUE"]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        lock_table_layout(
            self.table,
            fixed_widths={
                1: 100,
                2: 92,
                3: 92,
                4: 92,
                5: 106,
                6: 106,
                7: 126,
            },
            stretch_col=0,
            row_height=46,
            min_section_size=76,
            min_height=154,
        )
        self.table.setMaximumHeight(220)
        p_layout.addWidget(self.table)

        self.capacity_label = QLabel("Overall Event Occupancy: 0%")
        self.capacity_label.setStyleSheet("color:#d6e2f5;font-size:13px;font-weight:700;")
        self.capacity_label.setWordWrap(True)
        self.capacity_bar = QProgressBar()
        self.capacity_bar.setMinimumHeight(20)
        p_layout.addWidget(self.capacity_label)
        p_layout.addWidget(self.capacity_bar)
        p_layout.addStretch()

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
            self.cards["revenue"].set_value(f"{self.main_win.currency_symbol}0.00")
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

            self.cards["issued"].animate_value(int(report["total_issued"]), fmt="{:,.0f}")
            self.cards["active"].animate_value(int(active), fmt="{:,.0f}")
            self.cards["attendance"].animate_value(int(att_rate), fmt="{:,.0f}%")
            self.cards["revenue"].animate_value(float(report["revenue_usd"]), fmt=f"{self.main_win.currency_symbol}{{:,.2f}}")
            self.eb_pill.setText(f"EARLY BIRD ACTIVE: {report.get('early_bird_tickets', 0):,}")

            self.capacity_label.setText(
                f"Overall Event Occupancy: {active:,} / {report['capacity']:,} ({occ_rate}%)"
            )
            animate_progress_bar(self.capacity_bar, occ_rate)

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
                    f"{self.main_win.currency_symbol}{general_stats.get('revenue_usd', 0.0):,.2f}",
                ),
                (
                    "VIP",
                    report["vip_capacity"],
                    vip_stats.get("total_issued", 0),
                    vip_stats.get("valid_tickets", 0),
                    vip_stats.get("used_tickets", 0),
                    vip_stats.get("cancelled_tickets", 0),
                    report["ticket_types"]["VIP_REMAINING"],
                    f"{self.main_win.currency_symbol}{vip_stats.get('revenue_usd', 0.0):,.2f}",
                ),
            ]
            with batch_table_update(self.table):
                self.table.setRowCount(len(rows))
                for row, row_data in enumerate(rows):
                    for col, val in enumerate(row_data):
                        align = (
                            Qt.AlignmentFlag.AlignCenter
                            if col > 0
                            else Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                        )
                        self.table.setItem(row, col, make_table_item(val, align=align))
        except Exception as error:
            QMessageBox.critical(self, "Reports error", str(error))

    def export_csv(self, *_):
        if self.current_report is None:
            QMessageBox.information(self, "No report", "Select an event with data before exporting.")
            return
        safe_title = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in self.current_report["title"])
        default_folder = str(self.main_win.settings.get("default_export_folder", "")).strip()
        default_name = str(Path(default_folder) / f"{safe_title}_report.csv") if default_folder else f"{safe_title}_report.csv"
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
            self.main_win.notify("CSV report exported", Path(file_path).name, kind="success")
        except Exception as error:
            QMessageBox.critical(self, "Export failed", str(error))



class SettingsPage(QWidget):
    """Comprehensive Settings module styled to match Evently's dark-navy theme in a balanced 2-column grid."""

    def __init__(self, main_win):
        super().__init__()
        self.main_win = main_win
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(18)

        # Header matching Dashboard / Events eyebrow style
        header = QVBoxLayout()
        header.setSpacing(4)
        eyebrow = QLabel("SYSTEM / CONFIGURATION")
        eyebrow.setObjectName("Eyebrow")
        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Configure ticketing rules, 3D performance, check-in workflow, backups, and branding.")
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        header.addWidget(eyebrow)
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        def make_card(heading, desc):
            card = QFrame()
            card.setObjectName("SettingsCard")
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            lay = QVBoxLayout(card)
            lay.setContentsMargins(22, 18, 22, 20)
            lay.setSpacing(12)
            h = QLabel(heading)
            h.setObjectName("SectionTitle")
            d = QLabel(desc)
            d.setObjectName("HelperText")
            d.setWordWrap(True)
            lay.addWidget(h)
            lay.addWidget(d)
            return card, lay

        def make_field_label(text):
            lbl = QLabel(text)
            lbl.setObjectName("FieldLabel")
            lbl.setWordWrap(False)
            return lbl

        def make_form(parent_layout):
            form = QFormLayout()
            form.setContentsMargins(0, 4, 0, 0)
            form.setHorizontalSpacing(18)
            form.setVerticalSpacing(11)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            parent_layout.addLayout(form)
            return form

        def make_spin(lo, hi, val, suffix="", width=190):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(val)
            if suffix:
                sp.setSuffix(suffix)
            sp.setFixedHeight(38)
            sp.setMinimumWidth(width)
            sp.setMaximumWidth(width)
            return sp

        def make_combo(width=220):
            cb = QComboBox()
            cb.setFixedHeight(38)
            cb.setMinimumWidth(width)
            cb.setMaximumWidth(width)
            style_combobox_popup(cb)
            return cb

        def make_toggle_row(checkbox_text, spin_widget):
            chk = QCheckBox(checkbox_text)
            chk.setMinimumWidth(210)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(12)
            row.addWidget(chk, 1)
            row.addWidget(spin_widget, 0)
            chk.toggled.connect(spin_widget.setEnabled)
            return chk, row

        # --- Card 1 (Full Width, Balanced 2-Column Interior): Ticketing Rules ---
        c1, c1_lay = make_card(
            "1. Ticketing Rules",
            "Dynamic capacity, Early Bird discount, pricing, and On/Off time-window enforcement.",
        )
        c1_grid = QGridLayout()
        c1_grid.setContentsMargins(0, 4, 0, 0)
        c1_grid.setHorizontalSpacing(28)
        c1_grid.setVerticalSpacing(12)
        c1_grid.setColumnStretch(0, 1)
        c1_grid.setColumnStretch(1, 1)

        # Left sub-column: capacity, Early Bird & pricing
        left_form = QFormLayout()
        left_form.setContentsMargins(0, 0, 0, 0)
        left_form.setHorizontalSpacing(18)
        left_form.setVerticalSpacing(11)
        left_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.vip_cap_pct = make_spin(1, 50, 10, " %", width=200)
        self.eb_disc_pct = make_spin(0, 80, 20, " %", width=200)
        self.eb_alloc_pct = make_spin(0, 100, 20, " %", width=200)
        self.max_per_attendee = make_spin(1, 20, 4, " tickets", width=200)

        self.currency_combo = make_combo(width=200)
        for sym, label in (
            ("$", "$ (USD)"),
            ("€", "€ (EUR)"),
            ("£", "£ (GBP)"),
            ("EGP ", "EGP (Pound)"),
            ("SAR ", "SAR (Riyal)"),
            ("AED ", "AED (Dirham)"),
        ):
            self.currency_combo.addItem(label, sym)

        self.service_fee_pct = QDoubleSpinBox()
        self.service_fee_pct.setRange(0.0, 30.0)
        self.service_fee_pct.setDecimals(1)
        self.service_fee_pct.setSuffix(" %")
        self.service_fee_pct.setFixedHeight(38)
        self.service_fee_pct.setMinimumWidth(200)
        self.service_fee_pct.setMaximumWidth(200)

        left_form.addRow(make_field_label("Max VIP capacity"), self.vip_cap_pct)
        left_form.addRow(make_field_label("Early Bird discount"), self.eb_disc_pct)
        left_form.addRow(make_field_label("Early Bird allocation"), self.eb_alloc_pct)
        left_form.addRow(make_field_label("Max tickets per attendee"), self.max_per_attendee)
        left_form.addRow(make_field_label("Currency symbol"), self.currency_combo)
        left_form.addRow(make_field_label("Service fee"), self.service_fee_pct)
        c1_grid.addLayout(left_form, 0, 0, Qt.AlignmentFlag.AlignTop)

        # Right sub-column: Recessed time-window toggle panel
        windows_box = QFrame()
        windows_box.setObjectName("SettingsSubCard")
        w_lay = QVBoxLayout(windows_box)
        w_lay.setContentsMargins(18, 16, 18, 16)
        w_lay.setSpacing(14)

        w_title = QLabel("TIME-WINDOW GATES (ON / OFF)")
        w_title.setObjectName("Eyebrow")
        w_hint = QLabel("Toggle restrictions off to allow immediate sales, cancellations, or early check-in anytime.")
        w_hint.setObjectName("HelperText")
        w_hint.setWordWrap(True)
        w_lay.addWidget(w_title)
        w_lay.addWidget(w_hint)

        self.sales_cutoff_hrs = make_spin(0, 72, 1, " hrs before", width=165)
        self.enforce_sales_cutoff, sales_row = make_toggle_row("Enforce sales cutoff", self.sales_cutoff_hrs)

        self.cancel_hrs = make_spin(0, 168, 24, " hrs before", width=165)
        self.enforce_cancellation_window, cancel_row = make_toggle_row("Enforce cancellation window", self.cancel_hrs)

        self.checkin_hrs = make_spin(0, 72, 2, " hrs before", width=165)
        self.enforce_checkin_window, checkin_row = make_toggle_row("Enforce early check-in gate", self.checkin_hrs)

        w_lay.addLayout(sales_row)
        w_lay.addLayout(cancel_row)
        w_lay.addLayout(checkin_row)
        w_lay.addStretch()
        c1_grid.addWidget(windows_box, 0, 1, Qt.AlignmentFlag.AlignTop)

        c1_lay.addLayout(c1_grid)
        root.addWidget(c1)

        # --- Middle 2-Column Grid: Card 2 (Performance) | Card 3 (Operations) ---
        mid_grid = QGridLayout()
        mid_grid.setSpacing(18)
        mid_grid.setColumnStretch(0, 1)
        mid_grid.setColumnStretch(1, 1)

        c2, c2_lay = make_card(
            "2. Performance & Display",
            "Tune 3D venue rendering, subtle motion, startup page, and table density.",
        )
        f2 = make_form(c2_lay)

        self.venue_3d_mode = make_combo(width=235)
        self.venue_3d_mode.addItem("Auto (Plotly 3D)", "auto")
        self.venue_3d_mode.addItem("Fast Native Canvas", "native")

        self.startup_page = make_combo(width=235)
        for p in ("Dashboard", "Events", "Tickets", "Check-in", "Reports"):
            self.startup_page.addItem(p, p)

        self.table_density = make_combo(width=235)
        self.table_density.addItem("Comfortable (46px rows)", "comfortable")
        self.table_density.addItem("Compact (36px rows)", "compact")

        f2.addRow(make_field_label("3D Venue mode"), self.venue_3d_mode)
        f2.addRow(make_field_label("Default startup page"), self.startup_page)
        f2.addRow(make_field_label("Table row density"), self.table_density)

        self.show_3d_restaurants = QCheckBox("Show F&B / Restaurant kiosks in 3D Venue Hall")
        self.animations_enabled = QCheckBox("Enable lightweight UI animations (pill, KPI, dialog)")
        c2_lay.addSpacing(4)
        c2_lay.addWidget(self.show_3d_restaurants)
        c2_lay.addWidget(self.animations_enabled)
        c2_lay.addStretch()
        mid_grid.addWidget(c2, 0, 0)

        c3, c3_lay = make_card(
            "3. Check-in & Ticket Operations",
            "Streamline gate scanning, audio feedback, ticket previews, and deletion safeguards.",
        )
        c3_lay.addSpacing(4)
        self.checkin_autofocus = QCheckBox("Auto-focus Ticket Code input after each scan")
        self.scan_sound_enabled = QCheckBox("Play sound feedback on successful check-in")
        self.auto_open_ticket = QCheckBox("Auto-open Ticket Details after issuing a ticket")
        self.confirm_delete = QCheckBox("Confirm before deleting events or cancelling tickets")
        for chk in (self.checkin_autofocus, self.scan_sound_enabled, self.auto_open_ticket, self.confirm_delete):
            c3_lay.addWidget(chk)
        c3_lay.addStretch()
        mid_grid.addWidget(c3, 0, 1)

        root.addLayout(mid_grid)

        # --- Bottom 2-Column Grid: Card 4 (Database & Backup) | Card 5 (Branding & Diagnostics) ---
        bot_grid = QGridLayout()
        bot_grid.setSpacing(18)
        bot_grid.setColumnStretch(0, 1)
        bot_grid.setColumnStretch(1, 1)

        c4, c4_lay = make_card(
            "4. Database & Backup",
            "Create WAL-safe backups, restore verified snapshots, and set default export paths.",
        )
        self.auto_backup_on_exit = QCheckBox("Auto-backup database when closing Evently")
        c4_lay.addWidget(self.auto_backup_on_exit)

        f4 = make_form(c4_lay)

        def make_folder_row(placeholder):
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setFixedHeight(38)
            btn = QPushButton("Browse…")
            btn.setObjectName("SecondaryButton")
            btn.setFixedHeight(38)
            btn.setFixedWidth(92)
            btn.setCursor(Qt.PointingHandCursor)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            row.addWidget(edit, 1)
            row.addWidget(btn)
            btn.clicked.connect(lambda: self._browse_folder(edit))
            return edit, row

        self.backup_folder, bf_row = make_folder_row("Folder for automatic/manual backups...")
        self.export_folder, ef_row = make_folder_row("Default folder for CSV exports...")
        f4.addRow(make_field_label("Backup folder"), bf_row)
        f4.addRow(make_field_label("Export folder"), ef_row)

        db_btns = QHBoxLayout()
        db_btns.setSpacing(10)
        self.backup_btn = QPushButton("Backup Database Now")
        self.backup_btn.setObjectName("SecondaryButton")
        self.backup_btn.setFixedHeight(40)
        self.backup_btn.setCursor(Qt.PointingHandCursor)
        self.backup_btn.clicked.connect(self.backup_now)
        self.restore_btn = QPushButton("Restore Database")
        self.restore_btn.setObjectName("SecondaryButton")
        self.restore_btn.setFixedHeight(40)
        self.restore_btn.setCursor(Qt.PointingHandCursor)
        self.restore_btn.clicked.connect(self.restore_now)
        db_btns.addWidget(self.backup_btn)
        db_btns.addWidget(self.restore_btn)
        db_btns.addStretch()
        c4_lay.addSpacing(4)
        c4_lay.addLayout(db_btns)
        c4_lay.addStretch()
        bot_grid.addWidget(c4, 0, 0)

        c5, c5_lay = make_card(
            "5. Branding & Diagnostics",
            "Customize brand identity, default event location, and inspect SQLite health.",
        )
        f5 = make_form(c5_lay)
        self.brand_name = QLineEdit()
        self.brand_name.setFixedHeight(38)
        self.default_city = QLineEdit()
        self.default_city.setFixedHeight(38)
        self.default_venue = QLineEdit()
        self.default_venue.setFixedHeight(38)
        f5.addRow(make_field_label("Brand name"), self.brand_name)
        f5.addRow(make_field_label("Default city"), self.default_city)
        f5.addRow(make_field_label("Default venue"), self.default_venue)

        self.diag_label = QLabel("Click 'Check DB Integrity' to inspect the database.")
        self.diag_label.setWordWrap(True)
        self.diag_label.setStyleSheet(
            "background:#0d182b; border:1px solid #1f3352; border-radius:10px;"
            "padding:11px 13px; color:#cbd5e1; font-size:12px;"
        )
        c5_lay.addWidget(self.diag_label)

        diag_row = QHBoxLayout()
        self.integrity_btn = QPushButton("Check DB Integrity")
        self.integrity_btn.setObjectName("SecondaryButton")
        self.integrity_btn.setFixedHeight(38)
        self.integrity_btn.setCursor(Qt.PointingHandCursor)
        self.integrity_btn.clicked.connect(self.refresh_diagnostics)
        diag_row.addWidget(self.integrity_btn)
        diag_row.addStretch()
        c5_lay.addLayout(diag_row)
        c5_lay.addStretch()
        bot_grid.addWidget(c5, 0, 1)

        root.addLayout(bot_grid)

        # --- Action Bar ---
        action_bar = QHBoxLayout()
        action_bar.setContentsMargins(0, 6, 0, 12)
        action_bar.setSpacing(12)
        self.reset_btn = QPushButton("Reset to Defaults")
        self.reset_btn.setObjectName("SecondaryButton")
        self.reset_btn.setMinimumSize(164, 44)
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.clicked.connect(self.reset_defaults)
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setMinimumSize(164, 44)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_settings)
        action_bar.addStretch()
        action_bar.addWidget(self.reset_btn)
        action_bar.addWidget(self.save_btn)
        root.addLayout(action_bar)
        root.addStretch()

        self.load_from_settings(self.main_win.settings)

    def _browse_folder(self, line_edit):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder", line_edit.text().strip() or str(Path.home()))
        if folder:
            line_edit.setText(folder)

    def load_from_settings(self, s):
        self.vip_cap_pct.setValue(int(s.get("vip_capacity_pct", 10)))
        self.eb_disc_pct.setValue(int(s.get("early_bird_discount_pct", 20)))
        self.eb_alloc_pct.setValue(int(s.get("early_bird_allocation_pct", 20)))
        self.max_per_attendee.setValue(int(s.get("max_tickets_per_attendee", 4)))

        esc = bool(s.get("enforce_sales_cutoff", True))
        self.enforce_sales_cutoff.setChecked(esc)
        self.sales_cutoff_hrs.setValue(int(s.get("sales_cutoff_hours", 1)))
        self.sales_cutoff_hrs.setEnabled(esc)

        ecw = bool(s.get("enforce_cancellation_window", True))
        self.enforce_cancellation_window.setChecked(ecw)
        self.cancel_hrs.setValue(int(s.get("cancellation_hours_before", 24)))
        self.cancel_hrs.setEnabled(ecw)

        ech = bool(s.get("enforce_checkin_window", True))
        self.enforce_checkin_window.setChecked(ech)
        self.checkin_hrs.setValue(int(s.get("checkin_open_hours_before", 2)))
        self.checkin_hrs.setEnabled(ech)

        sym = str(s.get("currency_symbol", "$"))
        idx = self.currency_combo.findData(sym)
        if idx >= 0:
            self.currency_combo.setCurrentIndex(idx)
        self.service_fee_pct.setValue(float(s.get("service_fee_pct", 0.0)))

        m_idx = self.venue_3d_mode.findData(str(s.get("venue_3d_mode", "auto")))
        if m_idx >= 0:
            self.venue_3d_mode.setCurrentIndex(m_idx)
        self.show_3d_restaurants.setChecked(bool(s.get("show_3d_restaurants", True)))
        self.animations_enabled.setChecked(bool(s.get("animations_enabled", True)))
        p_idx = self.startup_page.findData(str(s.get("default_startup_page", "Dashboard")))
        if p_idx >= 0:
            self.startup_page.setCurrentIndex(p_idx)
        d_idx = self.table_density.findData(str(s.get("table_density", "comfortable")))
        if d_idx >= 0:
            self.table_density.setCurrentIndex(d_idx)

        self.checkin_autofocus.setChecked(bool(s.get("checkin_autofocus", True)))
        self.scan_sound_enabled.setChecked(bool(s.get("scan_sound_enabled", True)))
        self.auto_open_ticket.setChecked(bool(s.get("auto_open_ticket_after_purchase", False)))
        self.confirm_delete.setChecked(bool(s.get("confirm_before_delete", True)))

        self.auto_backup_on_exit.setChecked(bool(s.get("auto_backup_on_exit", False)))
        self.backup_folder.setText(str(s.get("backup_folder", "")))
        self.export_folder.setText(str(s.get("default_export_folder", "")))

        self.brand_name.setText(str(s.get("brand_name", "EVENTLY")))
        self.default_city.setText(str(s.get("default_city", "Cairo")))
        self.default_venue.setText(str(s.get("default_venue", "")))

    def collect_values(self):
        return {
            "vip_capacity_pct": self.vip_cap_pct.value(),
            "early_bird_discount_pct": self.eb_disc_pct.value(),
            "early_bird_allocation_pct": self.eb_alloc_pct.value(),
            "max_tickets_per_attendee": self.max_per_attendee.value(),
            "enforce_sales_cutoff": self.enforce_sales_cutoff.isChecked(),
            "sales_cutoff_hours": self.sales_cutoff_hrs.value(),
            "enforce_cancellation_window": self.enforce_cancellation_window.isChecked(),
            "cancellation_hours_before": self.cancel_hrs.value(),
            "enforce_checkin_window": self.enforce_checkin_window.isChecked(),
            "checkin_open_hours_before": self.checkin_hrs.value(),
            "currency_symbol": self.currency_combo.currentData(),
            "service_fee_pct": round(self.service_fee_pct.value(), 1),
            "venue_3d_mode": self.venue_3d_mode.currentData(),
            "show_3d_restaurants": self.show_3d_restaurants.isChecked(),
            "animations_enabled": self.animations_enabled.isChecked(),
            "default_startup_page": self.startup_page.currentData(),
            "table_density": self.table_density.currentData(),
            "checkin_autofocus": self.checkin_autofocus.isChecked(),
            "scan_sound_enabled": self.scan_sound_enabled.isChecked(),
            "auto_open_ticket_after_purchase": self.auto_open_ticket.isChecked(),
            "confirm_before_delete": self.confirm_delete.isChecked(),
            "auto_backup_on_exit": self.auto_backup_on_exit.isChecked(),
            "backup_folder": self.backup_folder.text().strip(),
            "default_export_folder": self.export_folder.text().strip(),
            "brand_name": self.brand_name.text().strip() or "EVENTLY",
            "default_city": self.default_city.text().strip(),
            "default_venue": self.default_venue.text().strip(),
        }

    def save_settings(self):
        try:
            updated = update_settings(self.collect_values())
            self.main_win.apply_settings(updated)
            self.main_win.notify("Settings saved", "All preferences applied live.", kind="success")
        except Exception as error:
            QMessageBox.critical(self, "Save failed", str(error))

    def reset_defaults(self):
        answer = QMessageBox.question(
            self,
            "Reset settings?",
            "Restore all Settings back to their original Evently defaults?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer != QMessageBox.Yes:
            return
        try:
            defaults = reset_settings_to_defaults()
            self.load_from_settings(defaults)
            self.main_win.apply_settings(defaults)
            self.main_win.notify("Defaults restored", "Original Evently rules active.", kind="warning")
        except Exception as error:
            QMessageBox.critical(self, "Reset failed", str(error))

    def backup_now(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_dir = self.backup_folder.text().strip() or str(Path(DB_PATH).parent)
        default_path = str(Path(base_dir) / f"evently_backup_{stamp}.db")
        dest, _ = QFileDialog.getSaveFileName(self, "Save Database Backup", default_path, "SQLite Database (*.db)")
        if not dest:
            return
        try:
            saved = backup_database(dest)
            self.main_win.notify("Backup created", Path(saved).name, kind="success")
        except Exception as error:
            QMessageBox.critical(self, "Backup failed", str(error))

    def restore_now(self):
        base_dir = self.backup_folder.text().strip() or str(Path(DB_PATH).parent)
        src, _ = QFileDialog.getOpenFileName(self, "Select Backup to Restore", base_dir, "SQLite Database (*.db *.bak)")
        if not src:
            return
        answer = QMessageBox.warning(
            self,
            "Restore database?",
            "This will replace the current database (a .pre_restore.bak safety copy will be created first).\n\nContinue?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer != QMessageBox.Yes:
            return
        try:
            restore_database(src)
            self.main_win.settings = get_all_settings()
            self.load_from_settings(self.main_win.settings)
            self.main_win.apply_settings(self.main_win.settings)
            self.refresh_diagnostics()
            self.main_win.notify("Database restored", Path(src).name, kind="success")
        except Exception as error:
            QMessageBox.critical(self, "Restore failed", str(error))

    def refresh_diagnostics(self):
        try:
            d = get_db_diagnostics()
            size_kb = d["size_bytes"] / 1024.0
            self.diag_label.setText(
                f"Path: {d['path']}\n"
                f"Size: {size_kb:,.1f} KB   |   Integrity: {d['integrity'].upper()}\n"
                f"Events: {d['events']:,}   •   Attendees: {d['attendees']:,}   •   "
                f"Tickets: {d['tickets']:,}   •   Check-ins: {d['checkins']:,}"
            )
        except Exception as error:
            self.diag_label.setText(f"Diagnostics error: {error}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Evently | Event Ticketing System")
        self.resize(1440, 900)
        self.setMinimumSize(1280, 800)
        self.selected_event_id = None
        self.settings = get_all_settings()
        self.currency_symbol = str(self.settings.get("currency_symbol", "$"))
        global _ANIMATIONS_ENABLED
        _ANIMATIONS_ENABLED = bool(self.settings.get("animations_enabled", True))

        root = AnimatedGradientBackground(self)
        self.bg_canvas = root
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(18)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(232)
        sidebar.setMaximumWidth(232)
        sidebar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        add_shadow(sidebar, blur=35, y=10, alpha=160)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 24, 17, 20)
        side.setSpacing(8)
        brand_row = QHBoxLayout()
        self.brand_label = QLabel("EVENT")
        self.brand_label.setObjectName("Brand")
        self.brand_accent_label = QLabel("LY")
        self.brand_accent_label.setObjectName("BrandAccent")
        brand_row.addWidget(self.brand_label)
        brand_row.addWidget(self.brand_accent_label)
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
            ("Settings", "⚙"),
        ]:
            button = QPushButton(f"{symbol}     {name}")
            button.setObjectName("NavButton")
            button.setMinimumHeight(44)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.PointingHandCursor)
            button.setProperty("active", name == "Dashboard")
            button.clicked.connect(lambda checked=False, n=name: self.navigate(n))
            side.addWidget(button)
            self.nav_buttons[name] = button
        side.addStretch()

        user_panel = QFrame()
        user_panel.setMinimumHeight(64)
        user_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        user_panel.setStyleSheet(
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1b2d4a,stop:1 #132036);"
            "border:1px solid #2a3d5b;border-radius:14px;"
        )
        user_layout = QVBoxLayout(user_panel)
        user_layout.setContentsMargins(12, 12, 12, 12)
        user_layout.setSpacing(2)
        role_lbl = QLabel("ADMINISTRATOR")
        role_lbl.setStyleSheet("color:#36d6c5;font-size:11px;font-weight:800;")
        ws_lbl = QLabel("Event Management Workspace")
        ws_lbl.setWordWrap(True)
        ws_lbl.setStyleSheet("color:#d6e2f5;font-size:12px;")
        user_layout.addWidget(role_lbl)
        user_layout.addWidget(ws_lbl)
        side.addWidget(user_panel)
        self.sidebar = sidebar
        self.nav_backdrop = SidebarActiveBackdrop(self.sidebar, radius=10)
        self.nav_indicator = SidebarActiveIndicator(self.sidebar, color="#36d6c5", width=4, v_inset=8, x_offset=6)
        self.toasts = ToastManager(self)
        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.dashboard = DashboardPage(self)
        self.events_page = EventsPage(self)
        self.tickets_page = TicketsPage(self)
        self.checkin_page = CheckInPage(self)
        self.reports_page = ReportsPage(self)
        self.settings_page = SettingsPage(self)

        self.dashboard_scroll = wrap_in_scroll_area(self.dashboard)
        self.events_scroll = wrap_in_scroll_area(self.events_page)
        self.tickets_scroll = wrap_in_scroll_area(self.tickets_page)
        self.checkin_scroll = wrap_in_scroll_area(self.checkin_page)
        self.reports_scroll = wrap_in_scroll_area(self.reports_page)
        self.settings_scroll = wrap_in_scroll_area(self.settings_page)

        self.page_scrolls = {
            "Dashboard": self.dashboard_scroll,
            "Events": self.events_scroll,
            "Tickets": self.tickets_scroll,
            "Check-in": self.checkin_scroll,
            "Reports": self.reports_scroll,
            "Settings": self.settings_scroll,
        }
        for scroll_page in self.page_scrolls.values():
            self.stack.addWidget(scroll_page)
        layout.addWidget(self.stack, 1)

        # Apply initial settings silently (brand, density, 3D mode, animations)
        self.apply_settings(self.settings, refresh_pages=False)

    def apply_settings(self, settings=None, refresh_pages=True):
        global _ANIMATIONS_ENABLED
        if settings is not None:
            self.settings = dict(settings)
        s = self.settings
        _ANIMATIONS_ENABLED = bool(s.get("animations_enabled", True))
        self.currency_symbol = str(s.get("currency_symbol", "$"))

        # Brand name split for teal accent on final 2 chars
        brand_text = str(s.get("brand_name", "EVENTLY")).strip() or "EVENTLY"
        if len(brand_text) > 2 and " " not in brand_text:
            self.brand_label.setText(brand_text[:-2])
            self.brand_accent_label.setText(brand_text[-2:])
        elif " " in brand_text:
            parts = brand_text.split(" ", 1)
            self.brand_label.setText(parts[0])
            self.brand_accent_label.setText(parts[1])
        else:
            self.brand_label.setText(brand_text)
            self.brand_accent_label.setText("")

        # Table density across all 5 tables
        compact = str(s.get("table_density", "comfortable")) == "compact"
        main_rh = 36 if compact else 46
        sub_rh = 34 if compact else 42
        for tbl, rh in (
            (self.events_page.table, main_rh),
            (self.tickets_page.table, main_rh),
            (self.checkin_page.queue_table, sub_rh),
            (self.checkin_page.log_table, sub_rh),
            (self.reports_page.table, main_rh),
        ):
            tbl.verticalHeader().setDefaultSectionSize(rh)

        # 3D Venue mode & restaurants
        if hasattr(self.dashboard, "venue_3d"):
            self.dashboard.venue_3d.apply_display_settings(
                mode=s.get("venue_3d_mode", "auto"),
                show_restaurants=bool(s.get("show_3d_restaurants", True)),
            )

        if refresh_pages:
            self.dashboard.mark_dirty()
            self.dashboard.refresh_all(silent=True, force=True)
            self.events_page.refresh_events()
            self.tickets_page.refresh_tickets()
            self.checkin_page.refresh_page()
            self.reports_page.refresh_report()

    def closeEvent(self, event):
        if self.settings.get("auto_backup_on_exit", False):
            try:
                folder = str(self.settings.get("backup_folder", "")).strip() or str(Path(DB_PATH).parent)
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_database(Path(folder) / f"evently_autobackup_{stamp}.db")
            except Exception as err:
                print(f"[Evently] Auto-backup failed: {err}")
        super().closeEvent(event)

    def notify(self, title, message="", kind="success", duration_ms=2600):
        return self.toasts.show(title, message=message, kind=kind, duration_ms=duration_ms)

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_indicator_synced", False):
            self._indicator_synced = True
            start_page = str(self.settings.get("default_startup_page", "Dashboard"))
            if start_page not in self.page_scrolls:
                start_page = "Dashboard"
            self.nav_backdrop.move_to(self.nav_buttons[start_page], animate=False)
            self.nav_indicator.move_to(self.nav_buttons[start_page], animate=False)
            QTimer.singleShot(0, lambda sp=start_page: (
                self.nav_backdrop.sync_position(animate=False),
                self.nav_indicator.sync_position(animate=False),
                self.navigate(sp) if sp != "Dashboard" else self.dashboard.refresh_all(silent=False, force=True),
            ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "nav_backdrop"):
            self.nav_backdrop.sync_position(animate=False)
        if hasattr(self, "nav_indicator"):
            self.nav_indicator.sync_position(animate=False)
        if hasattr(self, "toasts"):
            self.toasts.reposition()

    def navigate(self, name):
        target_scroll = self.page_scrolls.get(name)
        if name == "Dashboard":
            self.stack.setCurrentIndex(self.stack.indexOf(self.dashboard_scroll))
            self.dashboard.refresh_all(force=False)
        elif name == "Events":
            self.events_page.refresh_events()
            self.stack.setCurrentIndex(self.stack.indexOf(self.events_scroll))
        elif name == "Tickets":
            self.tickets_page.refresh_tickets()
            self.stack.setCurrentIndex(self.stack.indexOf(self.tickets_scroll))
        elif name == "Check-in":
            self.checkin_page.refresh_page()
            self.stack.setCurrentIndex(self.stack.indexOf(self.checkin_scroll))
        elif name == "Reports":
            self.reports_page.refresh_report()
            self.stack.setCurrentIndex(self.stack.indexOf(self.reports_scroll))
        elif name == "Settings":
            self.settings_page.load_from_settings(self.settings)
            self.settings_page.refresh_diagnostics()
            self.stack.setCurrentIndex(self.stack.indexOf(self.settings_scroll))

        for key, button in self.nav_buttons.items():
            button.setProperty("active", key == name)
            button.style().unpolish(button)
            button.style().polish(button)

        if name in self.nav_buttons:
            self.nav_backdrop.move_to(self.nav_buttons[name], animate=True)
            self.nav_indicator.move_to(self.nav_buttons[name], animate=True)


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