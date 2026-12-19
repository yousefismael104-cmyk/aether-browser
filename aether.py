import os, sys, json, shutil, time, re
from urllib.parse import urlparse, parse_qs
from PyQt6.QtCore import QUrl, Qt, QSize
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QTabWidget, QFileDialog, QPushButton, QStatusBar, QLabel
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInterceptor, QWebEngineProfile, QWebEngineSettings, QWebEnginePage

BASE = os.path.dirname(os.path.abspath(__file__))
CFG_FILE = os.path.join(BASE, "config.json")
BM_FILE = os.path.join(BASE, "bookmarks.json")
HIST_FILE = os.path.join(BASE, "history.json")
HOME_PATH = os.path.join(BASE, "home.html")
SET_PATH = os.path.join(BASE, "settings.html")
GAME_PATH = os.path.join(BASE, "games.html")

ENGINES = {
    "DuckDuckGo": "https://" + "duckduckgo.com/?q=",
    "Google": "https://" + "www.google.com/search?q=",
    "Bing": "https://" + "www.bing.com/search?q=",
    "Brave Search": "https://" + "search.brave.com/search?q="
}
BLOCKED = ["doubleclick.net", "googlesyndication.com", "google-analytics.com", "taboola.com", "outbrain.com", "criteo.com", "hotjar.com"]

ICONS = {
    "back": '<path d="M15 18l-6-6 6-6" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "fwd": '<path d="M9 18l6-6-6-6" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "reload": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
    "home": '<path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linejoin="round"/>',
    "star": '<polygon points="12 2 15.1 8.3 22 9.3 17 14.1 18.2 21 12 17.8 5.8 21 7 14.1 2 9.3 8.9 8.3 12 2" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linejoin="round"/>',
    "reader": '<path d="M4 6h16M4 10h16M4 14h10M4 18h12" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round"/>',
    "game": '<rect x="2" y="6" width="20" height="12" rx="4" stroke="#8ab4f8" stroke-width="2" fill="none"/><path d="M6 12h4M8 10v4M15 11h.01M18 13h.01" stroke="#8ab4f8" stroke-width="2" stroke-linecap="round"/>',
    "incognito": '<path d="M3 11h18M5 11l2-6h10l2 6" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round"/><circle cx="8" cy="16" r="2.5" stroke="#bdc1c6" stroke-width="2" fill="none"/><circle cx="16" cy="16" r="2.5" stroke="#bdc1c6" stroke-width="2" fill="none"/>',
    "shot": '<rect x="3" y="5" width="18" height="14" rx="2" stroke="#bdc1c6" stroke-width="2" fill="none"/><circle cx="12" cy="12" r="3" stroke="#bdc1c6" stroke-width="2" fill="none"/>',
    "menu": '<circle cx="12" cy="5" r="1.5" fill="#bdc1c6"/><circle cx="12" cy="12" r="1.5" fill="#bdc1c6"/><circle cx="12" cy="19" r="1.5" fill="#bdc1c6"/>',
    "plus": '<path d="M12 5v14M5 12h14" stroke="#bdc1c6" stroke-width="2" fill="none" stroke-linecap="round"/>'
}

def svg_icon(name):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{ICONS[name]}</svg>'.encode()
    pm = QPixmap(20, 20)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(svg).render(p)
    p.end()
    return QIcon(pm)

class Shield(QWebEngineUrlRequestInterceptor):
    def __init__(self, cb):
        super().__init__()
        self.cb, self.adblock, self.potato = cb, True, False
    def interceptRequest(self, info):
        u = info.requestUrl().toString().lower()
        if (self.adblock and any(d in u for d in BLOCKED)) or (self.potato and info.resourceType() == info.ResourceType.ResourceTypeFontResource):
            info.block(True)
            self.cb()

class AetherPage(QWebEnginePage):
    def __init__(self, profile, browser):
        super().__init__(profile, browser)
        self.b = browser
    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        u = url.toString()
        if u.startswith("aether://"):
            self.b.handle_internal(u)
            return False
        return True

class Aether(QMainWindow):
    def __init__(self, incognito=False):
        super().__init__()
        self.incognito = incognito
        self.setWindowTitle("Aether — Navigazione Anonima" if incognito else "Aether")
        if os.path.exists(os.path.join(BASE, "icon.svg")):
            self.setWindowIcon(QIcon(os.path.join(BASE, "icon.svg")))
        self.resize(1320, 850)

        self.cfg = {"potato": False, "engine": "DuckDuckGo", "adblock": True, "images": True}
        if os.path.exists(CFG_FILE):
            try: self.cfg.update(json.load(open(CFG_FILE)))
            except Exception: pass

        self.blocked = 0
        self.prof = QWebEngineProfile() if incognito else QWebEngineProfile.defaultProfile()
        self.shield = Shield(self.inc_block)
        self.prof.setUrlRequestInterceptor(self.shield)
        self.prof.downloadRequested.connect(self.on_dl)
        self.bms = json.load(open(BM_FILE)) if os.path.exists(BM_FILE) else [{"t": "YouTube", "u": "https://" + "youtube.com"}, {"t": "GitHub", "u": "https://" + "github.com"}]

        bg_main = "#16141c" if incognito else "#202124"
        bg_bar = "#252230" if incognito else "#35363a"
        self.setStyleSheet(f"""
            QMainWindow, QWidget#root {{ background: {bg_main}; }}
            QTabWidget::pane {{ border: none; }}
            QTabBar {{ background: {bg_main}; }}
            QTabBar::tab {{
                background: {bg_main}; color: #9aa0a6; padding: 8px 16px;
                border-top-left-radius: 8px; border-top-right-radius: 8px;
                margin-top: 4px; margin-left: 2px; font-size: 12px; min-width: 120px; max-width: 210px;
            }}
            QTabBar::tab:selected {{ background: {bg_bar}; color: #e8eaed; font-weight: 500; }}
            QTabBar::tab:hover:!selected {{ background: #292a2d; }}
            QWidget#navbar, QWidget#bmbar {{ background: {bg_bar}; border-bottom: 1px solid {bg_main}; }}
            QLineEdit {{
                background: {bg_main}; color: #e8eaed; border: 1px solid transparent;
                border-radius: 16px; padding: 6px 14px; font-size: 13px;
            }}
            QLineEdit:focus {{ border: 1px solid #8ab4f8; }}
            QPushButton {{ background: transparent; border-radius: 14px; padding: 5px; }}
            QPushButton:hover {{ background: rgba(255,255,255,0.12); }}
            QStatusBar {{ background: {bg_main}; color: #9aa0a6; font-size: 11px; }}
        """)

        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        navbar = QWidget(objectName="navbar")
        nlay = QHBoxLayout(navbar)
        nlay.setContentsMargins(8, 5, 8, 5)
        nlay.setSpacing(4)

        for ico, tip, fn in [("back", "Indietro", lambda: self.cur().back()), ("fwd", "Avanti", lambda: self.cur().forward()),
                             ("reload", "Ricarica", lambda: self.cur().reload()), ("home", "Nuova scheda", self.home_tab)]:
            b = QPushButton(icon=svg_icon(ico), iconSize=QSize(18, 18), toolTip=tip)
            b.clicked.connect(fn)
            nlay.addWidget(b)

        self.url = QLineEdit(placeholderText="Navigazione anonima — Cerca o digita URL" if incognito else "Cerca o digita un indirizzo web")
        self.url.returnPressed.connect(self.nav_to)
        nlay.addWidget(self.url)

        for ico, tip, fn in [
            ("star", "Aggiungi ai preferiti", self.add_bm),
            ("reader", "Modalità lettura pulita", self.reader),
            ("shot", "Cattura schermata (PNG)", self.take_screenshot),
            ("game", "Aether Arcade (Giochi Offline)", lambda: self.open_tab(QUrl.fromLocalFile(GAME_PATH))),
            ("incognito", "Nuova finestra Anonima", self.open_incognito),
            ("menu", "Impostazioni", self.open_settings_tab)
        ]:
            b = QPushButton(icon=svg_icon(ico), iconSize=QSize(18, 18), toolTip=tip)
            b.clicked.connect(fn)
            nlay.addWidget(b)

        self.lbl_sh = QLabel("0")
        self.lbl_sh.setToolTip("Tracker e pubblicità bloccati")
        self.lbl_sh.setStyleSheet("color:#8ab4f8;font-size:11px;font-weight:bold;padding:0 6px")
        nlay.addWidget(self.lbl_sh)

        self.bmbar = QWidget(objectName="bmbar")
        self.bmlay = QHBoxLayout(self.bmbar)
        self.bmlay.setContentsMargins(10, 2, 10, 4)
        self.bmlay.setSpacing(6)
        self.bmlay.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.draw_bms()

        self.tabs = QTabWidget(documentMode=True, tabsClosable=True, movable=True)
        b_add = QPushButton(icon=svg_icon("plus"), iconSize=QSize(16, 16), toolTip="Nuova scheda (Ctrl+T)")
        b_add.clicked.connect(self.home_tab)
        self.tabs.setCornerWidget(b_add, Qt.Corner.TopRightCorner)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.tab_changed)

        lay.addWidget(navbar)
        lay.addWidget(self.bmbar)
        lay.addWidget(self.tabs)

        self.status = QStatusBar()
        self.setStatusBar(self.status)

        QShortcut(QKeySequence("Ctrl+T"), self).activated.connect(self.home_tab)
        QShortcut(QKeySequence("Ctrl+W"), self).activated.connect(lambda: self.close_tab(self.tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(lambda: (self.url.setFocus(), self.url.selectAll()))
        QShortcut(QKeySequence("Ctrl+Shift+N"), self).activated.connect(self.open_incognito)

        self.apply_cfg()
        self.home_tab()

    def open_incognito(self):
        w = Aether(incognito=True)
        w.show()
        self._inc_win = w

    def take_screenshot(self):
        out_dir = os.path.expanduser("~/Immagini")
        os.makedirs(out_dir, exist_ok=True)
        fname = os.path.join(out_dir, f"Aether_{int(time.time())}.png")
        self.cur().grab().save(fname)
        self.status.showMessage(f"Screenshot salvato in Immagini: {os.path.basename(fname)}", 4000)

    def handle_internal(self, u):
        p = urlparse(u)
        if p.netloc == "save":
            q = parse_qs(p.query)
            self.cfg["potato"] = (q.get("potato", ["0"])[0] == "1")
            self.cfg["engine"] = q.get("engine", ["DuckDuckGo"])[0]
            self.cfg["adblock"] = (q.get("adblock", ["1"])[0] == "1")
            self.cfg["images"] = (q.get("images", ["1"])[0] == "1")
            json.dump(self.cfg, open(CFG_FILE, "w"), indent=2)
            self.apply_cfg()
        elif p.netloc == "pick-bg":
            f, _ = QFileDialog.getOpenFileName(self, "Scegli Sfondo", os.path.expanduser("~"), "Immagini (*.png *.jpg *.jpeg *.webp)")
            if f:
                ext = os.path.splitext(f)[1]
                shutil.copy(f, os.path.join(BASE, "wallpaper" + ext))
                html = open(HOME_PATH, encoding="utf-8").read()
                html = re.sub(r"background:#202124[^;]*;", f"background:#202124 url('wallpaper{ext}?v={int(time.time())}') center/cover no-repeat;", html)
                open(HOME_PATH, "w", encoding="utf-8").write(html)
                self.status.showMessage("Sfondo applicato! Apri una nuova scheda per vederlo.", 4000)
        elif p.netloc == "reset-bg":
            html = open(HOME_PATH, encoding="utf-8").read()
            html = re.sub(r"background:#202124[^;]*;", "background:#202124 center/cover no-repeat;", html)
            open(HOME_PATH, "w", encoding="utf-8").write(html)
            self.status.showMessage("Sfondo ripristinato.", 3000)
        elif p.netloc == "clear-data":
            self.prof.clearHttpCache()
            self.prof.cookieStore().deleteAllCookies()
            self.status.showMessage("Cache e cookie eliminati.", 3000)

    def open_settings_tab(self):
        q = f"?potato={int(self.cfg['potato'])}&engine={self.cfg['engine']}&adblock={int(self.cfg['adblock'])}&images={int(self.cfg['images'])}"
        u = QUrl.fromLocalFile(SET_PATH)
        u.setQuery(q[1:])
        self.open_tab(u)

    def apply_cfg(self):
        eco = self.cfg["potato"]
        self.shield.potato, self.shield.adblock = eco, self.cfg["adblock"]
        s = self.prof.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, not eco)
        s.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, not eco)
        s.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, not eco)
        s.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, self.cfg["images"])
        self.freeze_bg(eco)

    def inc_block(self):
        self.blocked += 1
        self.lbl_sh.setText(str(self.blocked))

    def freeze_bg(self, eco):
        c = self.tabs.currentIndex()
        for i in range(self.tabs.count()):
            v = self.tabs.widget(i)
            if v and v.page():
                v.page().setLifecycleState(v.page().LifecycleState.Frozen if (eco and i != c) else v.page().LifecycleState.Active)

    def reader(self):
        self.cur().page().runJavaScript("document.body.innerHTML='<div style=max-width:720px;margin:40px auto;font:19px/1.75 Georgia,serif;color:#e8eaed;white-space:pre-wrap>'+document.body.innerText+'</div>';document.body.style.background='#18191d';")

    def draw_bms(self):
        while self.bmlay.count():
            w = self.bmlay.takeAt(0).widget()
            if w: w.deleteLater()
        for b in self.bms:
            btn = QPushButton(b["t"][:18])
            btn.setStyleSheet("font-size:12px;color:#bdc1c6;padding:3px 9px;border-radius:10px")
            btn.clicked.connect(lambda _, u=b["u"]: self.open_tab(QUrl(u)))
            self.bmlay.addWidget(btn)

    def add_bm(self):
        u = self.cur().url().toString()
        if u.startswith("http"):
            self.bms.append({"t": (self.cur().title() or u)[:18], "u": u})
            json.dump(self.bms, open(BM_FILE, "w"))
    def draw_bms(self):
        while self.bmlay.count():
            w = self.bmlay.takeAt(0).widget()
            if w: w.deleteLater()
        for b in self.bms:
            btn = QPushButton(b["t"][:18])
            btn.setStyleSheet("font-size:12px;color:#bdc1c6;padding:3px 9px;border-radius:10px")
            btn.clicked.connect(lambda _, u=b["u"]: self.open_tab(QUrl(u)))
            self.bmlay.addWidget(btn)

    def add_bm(self):
        u = self.cur().url().toString()
        if u.startswith("http"):
            self.bms.append({"t": (self.cur().title() or u)[:18], "u": u})
            json.dump(self.bms, open(BM_FILE, "w"))
            self.draw_bms()

    def cur(self): return self.tabs.currentWidget()
    def home_tab(self): self.open_tab(QUrl.fromLocalFile(HOME_PATH))

    def open_tab(self, qurl):
        v = QWebEngineView()
        v.setPage(AetherPage(self.prof, self))
        v.setUrl(qurl)
        self.tabs.setCurrentIndex(self.tabs.addTab(v, "Caricamento..."))
        v.titleChanged.connect(lambda t, w=v: self.tabs.setTabText(self.tabs.indexOf(w), t[:20]))
        v.urlChanged.connect(lambda q, w=v: self.sync_url(q) if w == self.cur() else None)

    def sync_url(self, q):
        u = q.toString()
        if "settings.html" in u: self.url.setText("aether://settings")
        elif "games.html" in u: self.url.setText("aether://games")
        elif u.startswith("file:"): self.url.clear()
        else:
            self.url.setText(u)
            if not self.incognito and u.startswith("http"):
                h = json.load(open(HIST_FILE)) if os.path.exists(HIST_FILE) else []
                h.insert(0, {"u": u, "t": time.strftime("%H:%M")})
                json.dump(h[:200], open(HIST_FILE, "w"))

    def close_tab(self, i):
        if self.tabs.count() > 1:
            w = self.tabs.widget(i)
            self.tabs.removeTab(i)
            w.deleteLater()

    def nav_to(self):
        t = self.url.text().strip()
        if t in ("aether://settings", "settings"): self.open_settings_tab(); return
        if t in ("aether://games", "games"): self.open_tab(QUrl.fromLocalFile(GAME_PATH)); return
        if t:
            base = ENGINES.get(self.cfg["engine"], ENGINES["DuckDuckGo"])
            u = ("https://" + t if not t.startswith(("http://", "https://")) else t) if ("." in t and " " not in t) else (base + t.replace(" ", "+"))
            self.cur().setUrl(QUrl(u))

    def tab_changed(self, i):
        v = self.tabs.widget(i)
        if v: self.sync_url(v.url())
        if self.cfg["potato"]: self.freeze_bg(True)

    def on_dl(self, d):
        d.setDownloadDirectory(os.path.expanduser("~/Scaricati"))
        d.accept()
        self.status.showMessage(f"Download in Scaricati: {d.downloadFileName()}", 4000)

app = QApplication(sys.argv)
w = Aether()
w.show()
sys.exit(app.exec())
