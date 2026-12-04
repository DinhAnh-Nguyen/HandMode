"""Shared colors and the sidebar stylesheet."""

ACCENT = "#4f8cff"
ACCENT_SOFT = "rgba(79, 140, 255, 90)"
DANGER = "#ff5a5f"
OK = "#2ecc71"
BG = "#16181d"
PANEL = "#1f2229"
TEXT = "#e8eaf0"
MUTED = "#9aa0ad"

MODE_COLORS = {
    "OFF": "#6b7280",
    "IDLE": "#9aa0ad",
    "POINTER": ACCENT,
    "SCROLL": "#a78bfa",
    "SCRUB": "#f59e0b",
    "ZOOM": "#14b8a6",
    "TYPING": "#ec4899",
}

STYLESHEET = f"""
QWidget {{ color: {TEXT}; font-family: 'Segoe UI'; font-size: 10pt; }}
#Panel {{ background: {BG}; border: 1px solid #2c303a; border-top-left-radius: 14px;
         border-bottom-left-radius: 14px; }}
#Handle {{ background: {ACCENT}; border: none; color: white; font-size: 13pt;
          border-top-left-radius: 12px; border-bottom-left-radius: 12px; }}
#Handle:hover {{ background: #3b74e0; }}
#Title {{ font-size: 13pt; font-weight: 600; }}
#Muted {{ color: {MUTED}; font-size: 9pt; }}
#Section {{ color: {MUTED}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }}
QPushButton {{ background: {PANEL}; border: 1px solid #2c303a; border-radius: 8px;
              padding: 8px 10px; text-align: left; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #5b606b; }}
QPushButton#Toggle {{ font-size: 11pt; font-weight: 600; text-align: center; padding: 12px; }}
QPushButton#Toggle[on="true"] {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QPushButton#Seg {{ text-align: center; padding: 6px 4px; border-radius: 6px; }}
QPushButton#Seg:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: white; }}
QPushButton#Switch {{ padding: 8px 60px 8px 12px; }}
QPushButton#Collapse {{ text-align: center; padding: 0; font-size: 16pt; border-radius: 18px; }}
"""
