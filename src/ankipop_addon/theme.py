"""Colours and sizing for the lookup window.

The window is styled to look like the standalone tool rather than like a
plain stack of Qt widgets: a dark card, a serif headword, one amber accent.
It is its own top-level window, so having its own look does not fight with
Anki's chrome -- but it still follows Anki into light mode, where that
palette would be unreadable.

Sizes are kept here too, as "pixels at 100%", so the one scale factor
reaches the stylesheet as well as the fonts.
"""

NIGHT = {
    "bg": "#151c23",
    "panel": "#1f262e",
    "panel_alt": "#222b35",
    "border": "#2b3540",
    "text": "#e0e3e6",
    "muted": "#959faa",
    "accent": "#ffe666",
    "accent_hover": "#ffd633",
    "on_accent": "#1a1a1a",
    "bad": "#ff9a8a",
    "button": "#2a333d",
}

DAY = {
    "bg": "#fffaf0",
    "panel": "#ffffff",
    "panel_alt": "#f6f3ec",
    "border": "#d8cfbf",
    "text": "#1f2937",
    "muted": "#6b7280",
    "accent": "#e0a800",
    "accent_hover": "#c89400",
    "on_accent": "#1a1a1a",
    "bad": "#b4342a",
    "button": "#efe9dd",
}

MIN_SCALE, MAX_SCALE, SCALE_STEP = 0.8, 2.2, 0.1


def night_mode():
    try:
        from aqt.theme import theme_manager
        return bool(theme_manager.night_mode)
    except Exception:
        return False


def palette():
    return dict(NIGHT if night_mode() else DAY)


def clamp(scale):
    return max(MIN_SCALE, min(MAX_SCALE, round(float(scale), 2)))


def stylesheet(scale=1.0):
    colours = palette()

    def px(n):
        return max(1, int(round(n * scale)))

    colours.update({
        "word_px": px(23), "pron_px": px(13), "pos_px": px(12),
        "body_px": px(13), "small_px": px(11),
        "pad": px(6), "pad_wide": px(14), "radius": px(6),
    })
    return """
        QDialog { background: %(bg)s; }
        QDialog, QLabel, QRadioButton, QLineEdit, QPushButton {
            color: %(text)s;
            font-size: %(body_px)spx;
        }
        QLabel#word {
            font-family: Georgia, "Times New Roman", serif;
            font-size: %(word_px)spx;
            font-weight: 600;
        }
        QLabel#pron {
            font-family: Georgia, "Times New Roman", serif;
            font-size: %(pron_px)spx;
            color: %(muted)s;
        }
        QLabel#pos {
            font-size: %(pos_px)spx;
            font-style: italic;
            color: %(accent)s;
        }
        QLabel#heading {
            font-size: %(small_px)spx;
            color: %(muted)s;
        }
        QLabel#status {
            font-size: %(small_px)spx;
            color: %(muted)s;
        }
        QLabel#zoom {
            font-size: %(small_px)spx;
            color: %(muted)s;
        }
        QScrollArea#options {
            border: 1px solid %(border)s;
            border-radius: %(radius)spx;
            background: %(panel)s;
        }
        QScrollArea#options QWidget { background: %(panel)s; }
        QLineEdit {
            background: %(panel_alt)s;
            border: 1px solid %(border)s;
            border-radius: %(radius)spx;
            padding: %(pad)spx;
        }
        QPushButton {
            background: %(button)s;
            border: 1px solid %(border)s;
            border-radius: %(radius)spx;
            padding: %(pad)spx %(pad_wide)spx;
        }
        QPushButton:hover { border-color: %(accent)s; }
        QPushButton#add {
            background: %(accent)s;
            color: %(on_accent)s;
            border: none;
            font-weight: 600;
        }
        QPushButton#add:hover { background: %(accent_hover)s; }
        QPushButton#add:disabled {
            background: %(border)s;
            color: %(muted)s;
        }
        QPushButton#zoomstep {
            padding: %(pad)spx;
            min-width: %(pad_wide)spx;
        }
        QPushButton#pos {
            background: %(panel)s;
            color: %(muted)s;
            font-size: %(small_px)spx;
        }
        QPushButton#pos:checked {
            background: %(accent)s;
            color: %(on_accent)s;
            border-color: %(accent)s;
            font-weight: 600;
        }
    """ % colours
