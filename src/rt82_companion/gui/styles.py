"""Modern, minimal dark desktop stylesheet for RT82 Companion."""

APP_STYLESHEET = """
QMainWindow, QWidget#RootCanvas {
    background-color: #0B0D12;
    color: #F2F5FA;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #10141C;
    border-right: 1px solid #1E2432;
}

QLabel#BrandTitle {
    color: #F8FAFC;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: -0.2px;
}

QLabel#BrandSubtitle {
    color: #7E89A0;
    font-size: 11px;
    font-weight: 500;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #9AA5BC;
    border: none;
    border-radius: 9px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #171D29;
    color: #EEF2F8;
}

QPushButton#NavButton[active="true"] {
    background-color: #1B2333;
    color: #FFFFFF;
    font-weight: 600;
    border: 1px solid #2A354D;
}

QFrame#Card {
    background-color: #121620;
    border: 1px solid #1E2534;
    border-radius: 14px;
}

QFrame#SafetyBanner {
    background-color: #1A1610;
    border: 1px solid #4A3718;
    border-radius: 12px;
}

QFrame#DisplayBezel {
    background-color: #07080B;
    border: 2px solid #242B3A;
    border-radius: 18px;
}

QLabel#PageTitle {
    color: #F8FAFC;
    font-size: 22px;
    font-weight: 700;
}

QLabel#PageSubtitle {
    color: #8490A7;
    font-size: 13px;
}

QLabel#CardTitle {
    color: #E8EDF5;
    font-size: 14px;
    font-weight: 600;
}

QLabel#MutedText {
    color: #8793AA;
    font-size: 12px;
}

QLabel#MonoText {
    color: #C7D1E2;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 12px;
}

QLabel#BadgeGreen {
    background-color: #10281A;
    color: #4ADE80;
    border: 1px solid #1E5434;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeAmber {
    background-color: #2A1F0E;
    color: #FBBF24;
    border: 1px solid #574018;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#BadgeNeutral {
    background-color: #1A202E;
    color: #98A4BC;
    border: 1px solid #2B3448;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#SegmentButton {
    background-color: #161C28;
    color: #A6B1C6;
    border: 1px solid #252E40;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton#SegmentButton:hover {
    background-color: #1D2536;
    color: #F2F5FA;
}

QPushButton#SegmentButton[selected="true"] {
    background-color: #1ED760;
    color: #08120B;
    border: 1px solid #1ED760;
    font-weight: 700;
}

QPushButton#SecondaryButton {
    background-color: #171D2A;
    color: #DCE3EF;
    border: 1px solid #2A3449;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 600;
}

QPushButton#SecondaryButton:hover {
    background-color: #20293B;
    border-color: #3A4763;
}

QPushButton#ThemeCardButton {
    background-color: #151A26;
    color: #E6ECF5;
    border: 1px solid #252E40;
    border-radius: 11px;
    padding: 10px 12px;
    text-align: left;
}

QPushButton#ThemeCardButton:hover {
    background-color: #1B2232;
}

QPushButton#ThemeCardButton[selected="true"] {
    border: 2px solid #1ED760;
    background-color: #172326;
}

QCheckBox {
    color: #DCE3EF;
    spacing: 8px;
    font-size: 13px;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #354159;
    background-color: #151B27;
}

QCheckBox::indicator:checked {
    background-color: #1ED760;
    border-color: #1ED760;
}

QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #161C28;
    color: #F2F5FA;
    border: 1px solid #293347;
    border-radius: 8px;
    padding: 5px 10px;
    min-height: 24px;
}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: #3E4D6B;
}

QComboBox QAbstractItemView {
    background-color: #141925;
    color: #F2F5FA;
    border: 1px solid #2C374D;
    selection-background-color: #22304A;
}

QTableWidget {
    background-color: #0E121A;
    color: #DCE3EF;
    border: 1px solid #1F2736;
    border-radius: 10px;
    gridline-color: #1A2130;
    font-size: 12px;
}

QHeaderView::section {
    background-color: #151B28;
    color: #93A0B8;
    border: none;
    border-bottom: 1px solid #242D40;
    padding: 6px 8px;
    font-weight: 600;
    font-size: 11px;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
}

QScrollBar::handle:vertical {
    background: #283247;
    border-radius: 4px;
    min-height: 24px;
}
"""
