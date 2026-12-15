from __future__ import annotations

import base64
import os
import platform
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from . import __version__, backup, coffre, ocr, preview
from . import config as cfgmod
from .config import MAX_ZOOM, MIN_ZOOM, cache_dir as default_cache_dir, db_path, load_config, save_config
from .db import GedDB
from .icons import PALETTE, SHAPES, folder_png_bytes
from .search import format_date, format_size, list_children, list_extensions, recent_nodes, search_documents, search_nodes
from .vault import MAX_DEPTH, BadTypeError, DepthError, DuplicateNameError, Vault, VaultError, open_path, print_file, sha256_file, suggest_node_for

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    _BaseTk = TkinterDnD.Tk
    _HAS_DND = True
except Exception:
    _BaseTk = tk.Tk
    _HAS_DND = False

FONT_FAMILY = "Segoe UI" if platform.system() == "Windows" else "DejaVu Sans"

VIEWS = [("Par nom (A → Z)", "nom"), ("Par date", "date"), ("15 derniers dossiers ouverts", "recents"), ("Corbeille", "corbeille")]
DOC_SORTS = [("Par date", "date"), ("Par nom (A → Z)", "nom")]
THEMES = [("Clair", "clair"), ("Sombre", "sombre"), ("Contraste élevé", "contraste")]
PERIODS = [("Toutes les dates", None), ("7 derniers jours", 7), ("30 derniers jours", 30), ("12 derniers mois", 365), ("Cette année", 365)]

VIEW_BY_KEY = {key: label for label, key in VIEWS}
VIEW_KEY_BY_LABEL = {label: key for label, key in VIEWS}
DOC_SORT_BY_KEY = {key: label for label, key in DOC_SORTS}
DOC_SORT_KEY_BY_LABEL = {label: key for label, key in DOC_SORTS}
THEME_BY_KEY = {key: label for label, key in THEMES}

COMMON_EXTS = [
    "*.pdf", "*.docx", "*.doc", "*.odt", "*.ods", "*.odp", "*.pptx", "*.xlsx",
    "*.txt", "*.rtf", "*.csv", "*.md",
    "*.jpg", "*.jpeg", "*.png", "*.gif", "*.bmp", "*.webp", "*.tif", "*.tiff",
]
FILETYPES = [
    ("Documents courants", tuple(COMMON_EXTS)),
    ("PDF", ("*.pdf",)),
    ("Word", ("*.docx", "*.doc", "*.rtf")),
    ("OpenDocument", ("*.odt", "*.ods", "*.odp")),
    ("Images", ("*.jpg", "*.jpeg", "*.png", "*.gif", "*.bmp", "*.webp", "*.tif", "*.tiff")),
    ("Tous les fichiers", ("*.*",)),
]


class NodeDialog(tk.Toplevel):
    def __init__(self, parent, title, initial_name="", initial_color="#3b82f6", initial_shape="Classique"):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.color = initial_color
        self.shape = initial_shape
        ttk.Label(self, text="Nom :").grid(row=0, column=0, sticky="w", padx=8, pady=8)
        self.entry = ttk.Entry(self, width=32)
        self.entry.insert(0, initial_name)
        self.entry.grid(row=0, column=1, columnspan=3, padx=8, pady=8)
        ttk.Label(self, text="Couleur :").grid(row=1, column=0, sticky="w", padx=8)
        swatch = ttk.Frame(self)
        swatch.grid(row=1, column=1, columnspan=3, sticky="w", padx=8)
        self.swatch_buttons = {}
        for i, (name, hexv) in enumerate(PALETTE.items()):
            b = tk.Button(swatch, bg=hexv, width=2, relief="sunken" if hexv == self.color else "raised",
                          command=lambda h=hexv: self._pick_color(h))
            b.grid(row=0, column=i, padx=1)
            self.swatch_buttons[hexv] = b
        ttk.Label(self, text="Forme :").grid(row=2, column=0, sticky="w", padx=8, pady=8)
        self.combo = ttk.Combobox(self, values=SHAPES, state="readonly", width=14)
        self.combo.set(initial_shape)
        self.combo.grid(row=2, column=1, sticky="w", padx=8, pady=8)
        btns = ttk.Frame(self)
        btns.grid(row=3, column=0, columnspan=4, pady=10)
        ttk.Button(btns, text="OK", command=self._ok).grid(row=0, column=0, padx=6)
        ttk.Button(btns, text="Annuler", command=self.destroy).grid(row=0, column=1, padx=6)
        self.entry.focus_set()
        self.bind("<Return>", lambda e: self._ok())
        self.grab_set()

    def _pick_color(self, hexv):
        self.color = hexv
        for h, b in self.swatch_buttons.items():
            b.configure(relief="sunken" if h == hexv else "raised")

    def _ok(self):
        name = self.entry.get().strip()
        if not name:
            messagebox.showwarning("Nom manquant", "Veuillez donner un nom.", parent=self)
            return
        self.result = {"name": name, "color": self.color, "shape": self.combo.get()}
        self.destroy()


def ask_text(parent, title, label, initial="", show=None):
    win = tk.Toplevel(parent)
    win.title(title)
    win.transient(parent)
    win.resizable(False, False)
    result = {"value": None}
    ttk.Label(win, text=label).grid(row=0, column=0, columnspan=2, padx=10, pady=8, sticky="w")
    entry = ttk.Entry(win, width=36, show=show or "")
    entry.insert(0, initial)
    entry.grid(row=1, column=0, columnspan=2, padx=10, pady=4)
    ttk.Button(win, text="OK", command=lambda: _ok()).grid(row=2, column=0, padx=10, pady=8)
    ttk.Button(win, text="Annuler", command=win.destroy).grid(row=2, column=1, padx=10, pady=8)

    def _ok():
        result["value"] = entry.get().strip()
        win.destroy()

    entry.focus_set()
    win.bind("<Return>", lambda e: _ok())
    win.grab_set()
    win.wait_window()
    return result["value"]


class ClasseurApp(_BaseTk):
    def __init__(self, cfg, db: GedDB, vault_root: Path, cache: Path):
        super().__init__()
        self.cfg = cfg
        self.db = db
        self.vault = Vault(db, vault_root)
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.zoom = float(cfg.get("zoom", 1.0))
        self.sort_mode = cfg.get("sort", "nom")
        self.doc_sort = cfg.get("doc_sort", "date")
        self.current_node = None
        self.current_doc = None
        self.mode = "browse"
        self.theme = cfg.get("theme", "clair")
        self.tag_filter = None
        self._drag_doc = None
        self._icons = {}
        self._iid_node = {}
        self._preview_img = None
        self.job_queue = queue.Queue()
        self.result_queue = queue.Queue()
        self._menus = []
        self.title("GribouilleGED — mes documents bien rangés")
        self.minsize(880, 560)
        self.geometry("1024x640")
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self._build_menu()
        self._build_toolbar()
        self._build_main()
        self._build_statusbar()
        self._build_help_pane()
        self.apply_zoom()
        self.apply_theme()
        self._bind_keys()
        if _HAS_DND:
            try:
                self.drop_target_register(DND_FILES)
                self.dnd_bind("<<Drop>>", self._on_os_drop)
            except Exception:
                pass
        self.vault.write_welcome()
        self.refresh_tree()
        last = cfg.get("last_node")
        if last and self.db.get_node(last):
            self.open_node(int(last))
        else:
            roots = list_children(self.db, None, "nom")
            if roots:
                self.open_node(int(roots[0]["id"]))
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()
        self.after(200, self._poll_results)
        days = int(cfg.get("trash_days", 30) or 0)
        if days > 0:
            try:
                self.vault.purge_trash(days)
            except Exception:
                pass
        self._schedule_backup()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_help_pane(self):
        self.help_pane = ttk.Frame(self.main_pane)
        head = ttk.Frame(self.help_pane)
        head.pack(fill="x")
        ttk.Label(head, text="Aide — Guide rapide", style="Gros.TLabel").pack(side="left", padx=8, pady=6)
        ttk.Button(head, text="Fermer (F1)", command=lambda: self.toggle_help(False)).pack(side="right", padx=6, pady=6)
        self.help_text = tk.Text(self.help_pane, wrap="word", padx=10, pady=10)
        self.help_text.pack(fill="both", expand=True)
        self.help_text.insert("1.0", GUIDE)
        self.help_text.configure(state="disabled")
        self._help_visible = False

    def toggle_help(self, show=None):
        if show is None:
            show = not self._help_visible
        if show and not self._help_visible:
            self.main_pane.add(self.help_pane, weight=1)
            self._help_visible = True
        elif not show and self._help_visible:
            self.main_pane.forget(self.help_pane)
            self._help_visible = False

    def _schedule_backup(self):
        if self.cfg.get("backup_enabled", True):
            mins = max(1, int(self.cfg.get("backup_minutes", 10) or 10))
            self._backup_job = self.after(mins * 60 * 1000, self._backup_tick)

    def _backup_tick(self):
        self.job_queue.put(("backup",))
        self._schedule_backup()

    def _build_menu(self):
        menubar = tk.Menu(self)
        m_fichier = tk.Menu(menubar, tearoff=0)
        m_fichier.add_command(label="Nouveau classeur…", accelerator="Ctrl+N", command=self.cmd_new_classeur)
        m_fichier.add_command(label="Nouveau dossier…", accelerator="Ctrl+D", command=self.cmd_new_dossier)
        m_fichier.add_separator()
        m_fichier.add_command(label="Ajouter des fichiers…", accelerator="Ctrl+O", command=self.cmd_add_files)
        m_fichier.add_command(label="Ajouter un dossier complet…", command=self.cmd_add_folder)
        m_fichier.add_separator()
        m_fichier.add_command(label="Ouvrir le dossier de stockage", command=lambda: open_path(self.vault.root))
        m_fichier.add_separator()
        m_fichier.add_command(label="Créer un coffre chiffré (AES-256)…", command=self.cmd_coffre_create)
        m_fichier.add_command(label="Restaurer depuis un coffre chiffré…", command=self.cmd_coffre_restore)
        m_fichier.add_separator()
        m_fichier.add_command(label="Verrouiller l'accès par mot de passe…", command=self.cmd_lock_set)
        m_fichier.add_command(label="Retirer le verrouillage", command=self.cmd_lock_remove)
        m_fichier.add_separator()
        m_fichier.add_command(label="Exporter la liste des documents (CSV)…", command=self.cmd_export_csv)
        m_fichier.add_command(label="Vérifier l'intégrité des fichiers…", command=self.cmd_integrity)
        m_fichier.add_command(label="Options (sauvegarde auto, corbeille)…", command=self.cmd_options)
        m_fichier.add_separator()
        m_fichier.add_command(label="Quitter", accelerator="Ctrl+Q", command=self._on_close)
        menubar.add_cascade(label="Fichier", menu=m_fichier)
        m_aff = tk.Menu(menubar, tearoff=0)
        self.view_var = tk.StringVar(value=VIEW_BY_KEY[self.sort_mode])
        for label, key in VIEWS:
            m_aff.add_radiobutton(label=label, variable=self.view_var, value=label,
                                  command=lambda k=key: self.set_sort_mode(k))
        m_aff.add_separator()
        self.theme_var = tk.StringVar(value=THEME_BY_KEY[self.theme])
        for label, key in THEMES:
            m_aff.add_radiobutton(label="Thème " + label.lower(), variable=self.theme_var, value=label,
                                  command=lambda k=key: self.set_theme(k))
        m_aff.add_separator()
        m_aff.add_command(label="Statistiques…", command=self.cmd_stats)
        m_aff.add_command(label="Actualiser", accelerator="F5", command=self.refresh_all)
        menubar.add_cascade(label="Affichage", menu=m_aff)
        m_aide = tk.Menu(menubar, tearoff=0)
        m_aide.add_command(label="Afficher l'aide (F1)", accelerator="F1", command=lambda: self.toggle_help(True))
        m_aide.add_command(label="À propos de GribouilleGED", command=self.cmd_about)
        menubar.add_cascade(label="Aide", menu=m_aide)
        self._menus = [m_fichier, m_aff, m_aide]
        self.config(menu=menubar)

    def _build_toolbar(self):
        bar = ttk.Frame(self)
        bar.pack(side="top", fill="x", padx=6, pady=6)
        ttk.Label(bar, text="Rechercher :").pack(side="left")
        self.entry_search = ttk.Entry(bar, width=42)
        self.entry_search.pack(side="left", padx=4)
        self.entry_search.insert(0, "un nom de document, un mot dans une note ou un scan…")
        self.entry_search.bind("<FocusIn>", self._clear_placeholder)
        self.entry_search.bind("<Return>", lambda e: self.cmd_search())
        ttk.Button(bar, text="Rechercher", command=self.cmd_search).pack(side="left", padx=4)
        ttk.Button(bar, text="Avancée…", command=self.cmd_search_advanced).pack(side="left", padx=4)
        self.combo_hist = ttk.Combobox(bar, width=20, state="readonly",
                                       values=list(self.cfg.get("search_history", [])))
        self.combo_hist.pack(side="left", padx=4)
        self.combo_hist.bind("<<ComboboxSelected>>", self._on_history_pick)
        ttk.Button(bar, text="Tout voir", command=self.reset_view).pack(side="left", padx=4)
        ttk.Label(bar, text="  Voir :").pack(side="left", padx=(16, 2))
        self.view_menu = tk.OptionMenu(bar, self.view_var, *[l for l, _ in VIEWS],
                                       command=lambda _v: self.set_sort_mode(VIEW_KEY_BY_LABEL[self.view_var.get()]))
        self.view_menu.pack(side="left")

    def _clear_placeholder(self, _event):
        if self.entry_search.get().startswith("un nom de document"):
            self.entry_search.delete(0, "end")

    def _build_main(self):
        pane = ttk.PanedWindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=6, pady=4)
        self.main_pane = pane
        left = ttk.Frame(pane)
        pane.add(left, weight=1)
        ttk.Label(left, text="Mes classeurs et dossiers", style="Gros.TLabel").pack(anchor="w", padx=4, pady=(0, 4))
        tree_frame = ttk.Frame(left)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_frame, selectmode="browse")
        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Button-3>", self._tree_popup)
        self.tree_menu = tk.Menu(self, tearoff=0)
        right = ttk.PanedWindow(self, orient="vertical")
        pane.add(right, weight=3)
        top = ttk.Frame(right)
        right.add(top, weight=3)
        self.lbl_path = ttk.Label(top, text="Sélectionnez un dossier à gauche", style="Titre.TLabel")
        self.lbl_path.pack(anchor="w", padx=4, pady=(2, 4))
        btns = ttk.Frame(top)
        btns.pack(fill="x", padx=4, pady=2)
        ttk.Button(btns, text="Ajouter des fichiers…", command=self.cmd_add_files).pack(side="left", padx=2)
        ttk.Button(btns, text="Ajouter un dossier…", command=self.cmd_add_folder).pack(side="left", padx=2)
        ttk.Button(btns, text="Ouvrir", command=self.cmd_open_doc).pack(side="left", padx=2)
        ttk.Button(btns, text="Imprimer…", command=self.cmd_print).pack(side="left", padx=2)
        ttk.Button(btns, text="Extraire le texte", command=self.cmd_analyze_doc).pack(side="left", padx=2)
        ttk.Button(btns, text="Supprimer", command=self.cmd_delete_doc).pack(side="left", padx=2)
        ttk.Label(btns, text="  Trier :").pack(side="left", padx=(14, 2))
        self.doc_sort_var = tk.StringVar(value=DOC_SORT_BY_KEY[self.doc_sort])
        om = tk.OptionMenu(btns, self.doc_sort_var, *[l for l, _ in DOC_SORTS],
                           command=lambda _v: self.set_doc_sort(DOC_SORT_KEY_BY_LABEL[self.doc_sort_var.get()]))
        om.pack(side="left")
        ttk.Label(btns, text="  Étiquette :").pack(side="left", padx=(14, 2))
        self.tag_var = tk.StringVar(value="Toutes")
        self.combo_tags = ttk.Combobox(btns, textvariable=self.tag_var, state="readonly", width=16)
        self.combo_tags.pack(side="left")
        self.combo_tags.bind("<<ComboboxSelected>>", lambda e: self._on_tag_filter())
        ttk.Button(btns, text="Rafraîchir les étiquettes", command=self._reload_tags).pack(side="left", padx=2)
        list_frame = ttk.Frame(top)
        list_frame.pack(fill="both", expand=True, padx=4, pady=4)
        self.docs = ttk.Treeview(list_frame, selectmode="extended")
        sb2 = ttk.Scrollbar(list_frame, orient="vertical", command=self.docs.yview)
        self.docs.configure(yscrollcommand=sb2.set)
        self.docs.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self.docs.bind("<<TreeviewSelect>>", self._on_doc_select)
        self.docs.bind("<Double-1>", self._on_doc_double)
        self.docs.bind("<ButtonPress-1>", self._drag_start)
        self.docs.bind("<B1-Motion>", self._drag_motion)
        self.docs.bind("<ButtonRelease-1>", self._drag_release)
        self.docs_menu = tk.Menu(self, tearoff=0)
        self.docs.bind("<Button-3>", self._docs_popup)
        bottom = ttk.Frame(right)
        right.add(bottom, weight=2)
        ttk.Label(bottom, text="Aperçu et notes", style="Gros.TLabel").pack(anchor="w", padx=4, pady=(2, 2))
        prev = ttk.Frame(bottom)
        prev.pack(fill="both", expand=True, padx=4, pady=2)
        self.lbl_image = ttk.Label(prev)
        self.lbl_image.pack(side="left", padx=4, pady=4)
        self.lbl_image.bind("<Button-1>", lambda e: self.cmd_open_doc())
        rightpane = ttk.Frame(prev)
        rightpane.pack(side="left", fill="both", expand=True, padx=4)
        self.txt_preview = tk.Text(rightpane, wrap="word", height=8)
        self.txt_preview.pack(fill="both", expand=True)
        ttk.Label(rightpane, text="Note personnelle (elle sera retrouvée par la recherche) :").pack(anchor="w", pady=(4, 0))
        self.txt_notes = tk.Text(rightpane, wrap="word", height=3)
        self.txt_notes.pack(fill="x")
        ttk.Label(rightpane, text="Étiquettes (séparées par des virgules, ex. : impôt, urgent) :").pack(anchor="w", pady=(4, 0))
        self.entry_tags = ttk.Entry(rightpane)
        self.entry_tags.pack(fill="x")
        ttk.Button(rightpane, text="Enregistrer la note et les étiquettes", command=self.cmd_save_note).pack(anchor="w", pady=4)
        self._set_doc_columns("browse")
        self._reload_tags()

    def _build_statusbar(self):
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", padx=6, pady=4)
        self.lbl_status = ttk.Label(bar, text="Prêt.")
        self.lbl_status.pack(side="left")
        zoomf = ttk.Frame(bar)
        zoomf.pack(side="right")
        ttk.Button(zoomf, text="A−", width=3, command=lambda: self.set_zoom(self.zoom - 0.1)).pack(side="left")
        self.scale_zoom = ttk.Scale(zoomf, from_=MIN_ZOOM * 100, to=MAX_ZOOM * 100,
                                    orient="horizontal", length=130, command=self._on_scale)
        self.scale_zoom.set(self.zoom * 100)
        self.scale_zoom.pack(side="left", padx=4)
        self.lbl_zoom_pct = ttk.Label(zoomf, text="100 %", width=6)
        self.lbl_zoom_pct.pack(side="left")
        ttk.Button(zoomf, text="A+", width=3, command=lambda: self.set_zoom(self.zoom + 0.1)).pack(side="left", padx=(4, 0))
        ttk.Label(zoomf, text="Taille du texte").pack(side="left", padx=(6, 0))

    def _bind_keys(self):
        self.bind("<Control-f>", lambda e: self.entry_search.focus_set())
        self.bind("<Control-n>", lambda e: self.cmd_new_classeur())
        self.bind("<Control-d>", lambda e: self.cmd_new_dossier())
        self.bind("<Control-o>", lambda e: self.cmd_add_files())
        self.bind("<Control-q>", lambda e: self._on_close())
        self.bind("<F5>", lambda e: self.refresh_all())
        self.bind("<F1>", lambda e: self.toggle_help())
        self.tree.bind("<Delete>", lambda e: self.cmd_delete_node())
        self.docs.bind("<Delete>", lambda e: self.cmd_delete_doc())
        self.tree.bind("<F2>", lambda e: self.cmd_rename_node())

    def icon_for(self, color, shape):
        key = (color, shape)
        if key not in self._icons:
            data = base64.b64encode(folder_png_bytes(color, shape, 20))
            self._icons[key] = tk.PhotoImage(data=data)
        return self._icons[key]

    def set_status(self, text):
        self.lbl_status.configure(text=text)
        self.update_idletasks()

    def set_zoom(self, z):
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, round(float(z), 2)))
        self.scale_zoom.set(self.zoom * 100)
        self.apply_zoom()

    def _on_scale(self, value):
        self.set_zoom(float(value) / 100.0)

    def set_theme(self, theme):
        self.theme = theme
        self.cfg["theme"] = theme
        self.apply_theme()

    def apply_theme(self):
        dark = self.theme == "sombre"
        contrast = self.theme == "contraste"
        s = self.style
        if contrast:
            bg, fg, field, sel = "#000000", "#ffff00", "#000000", "#ffff00"
            self.configure(bg=bg)
            for st in ("TFrame", "TLabelframe"):
                s.configure(st, background=bg)
            s.configure("TLabel", background=bg, foreground=fg)
            s.configure("TButton", background=field, foreground=fg)
            s.configure("TEntry", fieldbackground=field, foreground=fg)
            s.configure("TCombobox", fieldbackground=field, foreground=fg)
            s.configure("Treeview", background=field, fieldbackground=field, foreground=fg)
            s.configure("Treeview.Heading", background=bg, foreground=fg)
            for w in (self.txt_preview, self.txt_notes, getattr(self, "help_text", None)):
                if w is not None:
                    w.configure(bg=field, fg=fg, insertbackground=fg)
            for m in self._menus:
                m.configure(bg=field, fg=fg, activebackground=sel, activeforeground="#000000")
        elif dark:
            bg, fg, field, sel = "#2b2b2b", "#e8e8e8", "#3c3c3c", "#264f78"
            self.configure(bg=bg)
            for st in ("TFrame", "TLabelframe"):
                s.configure(st, background=bg)
            s.configure("TLabel", background=bg, foreground=fg)
            s.configure("TButton", background=field, foreground=fg)
            s.configure("TEntry", fieldbackground=field, foreground=fg)
            s.configure("TCombobox", fieldbackground=field, foreground=fg)
            s.configure("Treeview", background=field, fieldbackground=field, foreground=fg)
            s.configure("Treeview.Heading", background=bg, foreground=fg)
            s.configure("Horizontal.TScale", background=bg)
            for w in (self.txt_preview, self.txt_notes, getattr(self, "help_text", None)):
                if w is not None:
                    w.configure(bg=field, fg=fg, insertbackground=fg)
            for m in self._menus:
                m.configure(bg=field, fg=fg, activebackground=sel, activeforeground=fg)
        else:
            self.configure(bg="")
            s.configure("TFrame", background="")
            s.configure("TLabel", background="", foreground="")
            s.configure("TButton", background="", foreground="")
            s.configure("TEntry", fieldbackground="", foreground="")
            s.configure("TCombobox", fieldbackground="", foreground="")
            s.configure("Treeview", background="", fieldbackground="", foreground="")
            s.configure("Treeview.Heading", background="", foreground="")
            for w in (self.txt_preview, self.txt_notes, getattr(self, "help_text", None)):
                if w is not None:
                    w.configure(bg="white", fg="black", insertbackground="black")
            for m in self._menus:
                m.configure(bg="", fg="", activebackground="", activeforeground="")
        self.apply_zoom()

    def apply_zoom(self):
        z = self.zoom
        fam = FONT_FAMILY
        base = max(8, int(round(10 * z)))
        s = self.style
        for st in ("TLabel", "TButton", "TEntry", "TCombobox", "TMenubutton", "TNotebook.Tab", "TCheckbutton", "TRadiobutton"):
            s.configure(st, font=(fam, base))
        s.configure("Treeview", font=(fam, base), rowheight=max(16, int(round(22 * z))))
        s.configure("Treeview.Heading", font=(fam, base, "bold"))
        s.configure("Titre.TLabel", font=(fam, max(11, int(round(13 * z))), "bold"))
        s.configure("Gros.TLabel", font=(fam, max(9, int(round(11 * z))), "bold"))
        self.tk.call("tk", "scaling", z)
        for m in self._menus:
            m.configure(font=(fam, base))
        self.tree.column("#0", width=max(140, int(round(250 * z))))
        self._set_doc_columns(self.mode, keep_widths=True)
        self.lbl_zoom_pct.configure(text="%d %%" % int(round(z * 100)))
        self.txt_preview.configure(font=(fam, base))
        self.txt_notes.configure(font=(fam, base))
        self.cfg["zoom"] = self.zoom

    def _set_doc_columns(self, mode, keep_widths=False):
        z = self.zoom
        if mode == "search":
            cols = ("quoi", "nom", "detail", "date", "extrait")
            heads = ("", "Nom", "Emplacement", "Date", "Extrait du texte")
            widths = (70, 260, 220, 100, 260)
        else:
            cols = ("nom", "taille", "date", "indexe", "notes")
            heads = ("Nom du document", "Taille", "Modifié le", "Texte extrait", "Note")
            widths = (320, 80, 120, 110, 220)
        self.docs["columns"] = cols
        for c, h, w in zip(cols, heads, widths):
            self.docs.heading(c, text=h)
            self.docs.column(c, width=max(50, int(round(w * z))), anchor="w", stretch=(c == "nom"))
        self.docs.heading("#0", text="")
        self.docs.column("#0", width=2, minwidth=2)

    def set_sort_mode(self, mode):
        self.sort_mode = mode
        self.cfg["sort"] = mode
        self.refresh_tree()

    def set_doc_sort(self, mode):
        self.doc_sort = mode
        self.cfg["doc_sort"] = mode
        self.refresh_docs()

    def refresh_all(self):
        self.refresh_tree()
        self.refresh_docs()
        self.set_status("Actualisé.")

    def refresh_tree(self):
        self.tree.delete(*self.tree.get_children())
        self._iid_node = {}
        if self.sort_mode == "recents":
            for node in recent_nodes(self.db, 15):
                if node["hidden"]:
                    continue
                iid = "r%d" % node["id"]
                self._iid_node[iid] = node["id"]
                self.tree.insert("", "end", iid=iid, text=node["name"],
                                 image=self.icon_for("#eab308", "Rond"))
            if not self.tree.get_children():
                self.tree.insert("", "end", iid="vide", text="Aucun dossier ouvert récemment", tags=("vide",))
            return
        if self.sort_mode == "corbeille":
            trash_id = self.db.get_kv("trash_id")
            if trash_id:
                for node in list_children(self.db, int(trash_id), "nom"):
                    iid = str(node["id"])
                    self._iid_node[iid] = node["id"]
                    self.tree.insert("", "end", iid=iid, text=node["name"],
                                     image=self.icon_for(node["color"], node["shape"]))
            if not self.tree.get_children():
                self.tree.insert("", "end", iid="vide", text="La corbeille est vide", tags=("vide",))
            return
        self._insert_children(None)

    def _insert_children(self, parent_id):
        parent_iid = "" if parent_id is None else str(parent_id)
        for node in list_children(self.db, parent_id, self.sort_mode):
            if node["hidden"]:
                continue
            iid = str(node["id"])
            self._iid_node[iid] = node["id"]
            self.tree.insert(parent_iid, "end", iid=iid, text=node["name"],
                             image=self.icon_for(node["color"], node["shape"]))
            self._insert_children(node["id"])

    def open_node(self, node_id):
        self.current_node = node_id
        self.db.touch_opened(node_id)
        self.cfg["last_node"] = node_id
        node = self.db.get_node(node_id)
        self.lbl_path.configure(text=self.db.node_path_label(node_id) +
                                "   (%d document%s)" % (self.db.count_documents(node_id),
                                                        "s" if self.db.count_documents(node_id) > 1 else ""))
        if self.sort_mode != "recents":
            iid = str(node_id)
            if self.tree.exists(iid):
                self.tree.selection_set(iid)
                self.tree.see(iid)
        self.mode = "browse"
        self._set_doc_columns("browse")
        self.refresh_docs()

    def _on_tree_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "vide":
            return
        node_id = self._iid_node.get(iid)
        if node_id:
            self.open_node(node_id)

    def refresh_docs(self):
        self.docs.delete(*self.docs.get_children())
        if self.mode != "browse" or self.current_node is None:
            return
        tag = None if self.tag_var.get() in ("Toutes", "") else self.tag_var.get()
        for doc in self.db.list_documents(self.current_node, self.doc_sort, tag=tag):
            self._insert_doc_row(doc)

    def _reload_tags(self):
        values = ["Toutes"] + self.db.all_tags()
        self.combo_tags["values"] = values
        if self.tag_var.get() not in values:
            self.tag_var.set("Toutes")

    def _on_tag_filter(self):
        self.tag_filter = None if self.tag_var.get() == "Toutes" else self.tag_var.get()
        self.refresh_docs()

    def _insert_doc_row(self, doc):
        self.docs.insert("", "end", iid=str(doc["id"]), values=(
            doc["name"], format_size(doc["size"]), format_date(doc["file_date"]),
            "Oui" if doc["analyse_ok"] else "—", (doc["notes"] or "")[:60]))

    def _on_history_pick(self, _event):
        v = self.combo_hist.get()
        if v:
            self.entry_search.delete(0, "end")
            self.entry_search.insert(0, v)
            self.cmd_search()

    def _push_history(self, q):
        hist = [h for h in (self.cfg.get("search_history") or []) if h != q]
        hist.insert(0, q)
        self.cfg["search_history"] = hist[:10]
        self.combo_hist["values"] = self.cfg["search_history"]

    def cmd_search(self):
        q = self.entry_search.get().strip()
        if q.startswith("un nom de document"):
            q = ""
        if not q:
            self.reset_view()
            return
        self._push_history(q)
        self.mode = "search"
        self._set_doc_columns("search")
        self.docs.delete(*self.docs.get_children())
        docs = search_documents(self.db, q)
        nodes = search_nodes(self.db, q)
        for node in nodes:
            iid = "n%d" % node["id"]
            parent = self.db.get_node(node["parent_id"]) if node["parent_id"] else None
            self.docs.insert("", "end", iid=iid, values=(
                "Dossier", node["name"],
                (parent["name"] + " / ") if parent else "(racine)",
                format_date(node["updated_at"])))
        for doc in docs:
            iid = "d%d" % doc["id"]
            self.docs.insert("", "end", iid=iid, values=(
                "Document", doc["name"], doc["node_name"] + " / " + doc["name"],
                format_date(doc["file_date"]), (doc["extrait"] or "")[:120] if "extrait" in doc.keys() else ""))
        self.lbl_path.configure(text='Résultats pour « %s » : %d document(s), %d dossier(s)' % (q, len(docs), len(nodes)))
        self.set_status("Recherche terminée.")

    def reset_view(self):
        self.mode = "browse"
        self._set_doc_columns("browse")
        if self.current_node:
            self.lbl_path.configure(text=self.db.node_path_label(self.current_node))
        self.refresh_docs()

    def _on_doc_select(self, _event):
        sel = self.docs.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("n"):
            node_id = int(iid[1:])
            self.open_node(node_id)
            return
        if iid.startswith("d"):
            doc_id = int(iid[1:])
        else:
            doc_id = int(iid)
        self.current_doc = doc_id
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        self._show_doc(doc)

    def _on_doc_double(self, _event):
        sel = self.docs.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("n"):
            self.open_node(int(iid[1:]))
            return
        self.cmd_open_doc()

    def _show_doc(self, doc):
        self.txt_notes.delete("1.0", "end")
        self.txt_notes.insert("1.0", doc["notes"] or "")
        self.entry_tags.delete(0, "end")
        self.entry_tags.insert(0, doc["tags"] or "")
        self._preview_img = None
        self.lbl_image.configure(image="")
        path = self.vault.document_abs_path(doc)
        ext = doc["ext"]
        img = None
        if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".pdf"):
            img = preview.document_preview(path, self.cache)
        elif ext in (".docx", ".doc", ".odt", ".ods", ".odp", ".pptx", ".xlsx"):
            img = preview.office_cached(path, self.cache)
            if img is None:
                self.set_status("Préparation de l'aperçu en arrière-plan…")
                self.job_queue.put(("preview", doc["id"]))
        if img:
            try:
                self._preview_img = tk.PhotoImage(file=img)
                self.lbl_image.configure(image=self._preview_img)
            except tk.TclError:
                img = None
        text = preview.text_preview(path)
        if not text and ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"):
            text = "Image : cliquez sur l'aperçu pour l'ouvrir.\nLe texte sera extrait automatiquement pour la recherche (OCR)."
        if not text:
            text = "Pas d'aperçu texte pour ce format. Cliquez sur « Ouvrir » pour voir le document."
        self.txt_preview.configure(state="normal")
        self.txt_preview.delete("1.0", "end")
        self.txt_preview.insert("1.0", text)
        self.txt_preview.configure(state="disabled")

    def _selected_node(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return self._iid_node.get(sel[0])

    def _selected_doc(self):
        sel = self.docs.selection()
        if not sel:
            return None
        iid = sel[0]
        if iid.startswith("d"):
            return int(iid[1:])
        if iid.isdigit():
            return int(iid)
        return None

    def _selected_docs(self):
        out = []
        for iid in self.docs.selection():
            if iid.startswith("d"):
                out.append(int(iid[1:]))
            elif iid.isdigit():
                out.append(int(iid))
        return out

    def cmd_new_classeur(self):
        dlg = NodeDialog(self, "Nouveau classeur", initial_color="#3b82f6", initial_shape="Classique")
        self.wait_window(dlg)
        if not dlg.result:
            return
        try:
            node = self.vault.create_node(None, "classeur", dlg.result["name"],
                                          dlg.result["color"], dlg.result["shape"])
        except (DuplicateNameError, VaultError) as exc:
            messagebox.showerror("Impossible de créer le classeur", str(exc))
            return
        self.refresh_tree()
        self.open_node(int(node["id"]))
        self.set_status("Classeur « %s » créé." % node["name"])

    def cmd_new_dossier(self):
        parent = self._selected_node()
        if parent is None:
            parent = self.current_node
        if parent is None:
            messagebox.showinfo("Choisissez un dossier", "Sélectionnez d'abord un classeur ou un dossier à gauche.")
            return
        node = self.db.get_node(parent)
        if int(node["depth"]) >= MAX_DEPTH:
            messagebox.showinfo("Limite atteinte",
                                "On ne peut pas descendre au-delà de %d niveaux de dossiers." % MAX_DEPTH)
            return
        dlg = NodeDialog(self, "Nouveau dossier", initial_color=node["color"], initial_shape=node["shape"])
        self.wait_window(dlg)
        if not dlg.result:
            return
        try:
            new = self.vault.create_node(parent, "dossier", dlg.result["name"],
                                         dlg.result["color"], dlg.result["shape"])
        except (DuplicateNameError, DepthError, BadTypeError, VaultError) as exc:
            messagebox.showerror("Impossible de créer le dossier", str(exc))
            return
        self.refresh_tree()
        if self.tree.exists(str(parent)):
            self.tree.item(str(parent), open=True)
        self.open_node(int(new["id"]))
        self.set_status("Dossier « %s » créé." % new["name"])

    def cmd_rename_node(self):
        node_id = self._selected_node()
        if not node_id:
            return
        node = self.db.get_node(node_id)
        new_name = ask_text(self, "Renommer", "Nouveau nom :", node["name"])
        if not new_name or new_name == node["name"]:
            return
        try:
            self.vault.rename_node(node_id, new_name)
        except (DuplicateNameError, VaultError) as exc:
            messagebox.showerror("Impossible de renommer", str(exc))
            return
        self.refresh_tree()
        if self.current_node:
            self.lbl_path.configure(text=self.db.node_path_label(self.current_node))
        self.set_status("Renommé en « %s »." % new_name)

    def cmd_change_style(self, ask_color=True):
        node_id = self._selected_node()
        if not node_id:
            return
        node = self.db.get_node(node_id)
        if ask_color:
            choix = colorchooser.askcolor(color=node["color"], title="Couleur du dossier")
            if choix and choix[1]:
                self.vault.set_style(node_id, color=choix[1])
        else:
            dlg = NodeDialog(self, "Forme du dossier", node["name"], node["color"], node["shape"])
            self.wait_window(dlg)
            if dlg.result:
                self.vault.set_style(node_id, color=dlg.result["color"], shape=dlg.result["shape"])
        self.refresh_tree()

    def cmd_delete_node(self):
        node_id = self._selected_node()
        if not node_id:
            return
        node = self.db.get_node(node_id)
        if self.vault.in_trash(node_id):
            label = "le classeur" if node["type"] == "classeur" else "le dossier"
            if not messagebox.askyesno("Supprimer définitivement",
                                       "Supprimer définitivement %s « %s » et tout son contenu ?\nCette action est irréversible." % (label, node["name"])):
                return
            self.vault.delete_node(node_id)
            if self.current_node == node_id:
                self.current_node = None
            self.set_status("Supprimé définitivement.")
        else:
            if not messagebox.askyesno("Corbeille",
                                       "Mettre « %s » à la corbeille ?\nVous pourrez le restaurer ensuite." % node["name"]):
                return
            self.vault.trash_node(node_id)
            if self.current_node == node_id:
                self.current_node = None
            self.set_status("Mis à la corbeille (menu Affichage → Corbeille pour restaurer).")
        self.refresh_tree()
        self.refresh_docs()

    def cmd_restore_node(self):
        node_id = self._selected_node()
        if not node_id:
            return
        try:
            self.vault.restore_node(node_id)
        except (VaultError, DuplicateNameError, DepthError) as exc:
            messagebox.showerror("Impossible de restaurer", str(exc))
            return
        self.refresh_tree()
        self.set_status("Dossier restauré.")

    def cmd_empty_trash(self):
        trash_id = self.db.get_kv("trash_id")
        if not trash_id:
            return
        if not messagebox.askyesno("Vider la corbeille", "Supprimer définitivement tout le contenu de la corbeille ?"):
            return
        for child in list_children(self.db, int(trash_id), "nom"):
            self.vault.delete_node(int(child["id"]))
        for doc in self.db.list_documents(int(trash_id)):
            self.vault.delete_document(int(doc["id"]))
        self.refresh_tree()
        self.refresh_docs()
        self.set_status("Corbeille vidée.")

    def cmd_add_files(self):
        if self.current_node is None:
            messagebox.showinfo("Choisissez un dossier", "Sélectionnez d'abord un dossier à gauche.")
            return
        paths = filedialog.askopenfilenames(title="Choisir des fichiers à classer", filetypes=FILETYPES)
        if not paths:
            return
        self.job_queue.put(("import_files", self.current_node, list(paths)))
        self.set_status("Ajout de %d fichier(s) en cours…" % len(paths))

    def cmd_add_folder(self):
        if self.current_node is None:
            messagebox.showinfo("Choisissez un dossier", "Sélectionnez d'abord un dossier à gauche.")
            return
        path = filedialog.askdirectory(title="Choisir un dossier à importer")
        if not path:
            return
        self.job_queue.put(("import_tree", self.current_node, path))
        self.set_status("Import du dossier en cours…")

    def cmd_open_doc(self):
        doc_id = self._selected_doc()
        if not doc_id and self.current_doc:
            doc_id = self.current_doc
        if not doc_id:
            return
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        open_path(self.vault.document_abs_path(doc))

    def cmd_analyze_doc(self):
        doc_ids = self._selected_docs() or ([self.current_doc] if self.current_doc else [])
        if not doc_ids:
            return
        for doc_id in doc_ids:
            self.job_queue.put(("analyze", doc_id))
        self.set_status("Extraction du texte en cours (%d document(s))…" % len(doc_ids))

    def cmd_delete_doc(self):
        doc_ids = self._selected_docs()
        if not doc_ids:
            return
        if len(doc_ids) > 1:
            if self.vault.document_in_trash(doc_ids[0]):
                if not messagebox.askyesno("Supprimer définitivement",
                                           "Supprimer définitivement %d documents du disque ?\nCette action est irréversible." % len(doc_ids)):
                    return
                for doc_id in doc_ids:
                    self.vault.delete_document(doc_id)
                self.set_status("%d documents supprimés définitivement." % len(doc_ids))
            else:
                if not messagebox.askyesno("Corbeille", "Mettre %d documents à la corbeille ?" % len(doc_ids)):
                    return
                for doc_id in doc_ids:
                    self.vault.trash_document(doc_id)
                self.set_status("%d documents mis à la corbeille." % len(doc_ids))
            if self.current_doc in doc_ids:
                self.current_doc = None
                self._show_doc_empty()
            self.refresh_docs()
            self._reload_tags()
            return
        doc_id = doc_ids[0]
        doc = self.db.get_document(doc_id)
        if self.vault.document_in_trash(doc_id):
            if not messagebox.askyesno("Supprimer définitivement",
                                       "Supprimer définitivement « %s » du disque ?\nCette action est irréversible." % doc["name"]):
                return
            self.vault.delete_document(doc_id)
            self.set_status("Document supprimé définitivement.")
        else:
            if not messagebox.askyesno("Corbeille", "Mettre « %s » à la corbeille ?" % doc["name"]):
                return
            self.vault.trash_document(doc_id)
            self.set_status("Mis à la corbeille.")
        if self.current_doc == doc_id:
            self.current_doc = None
            self._show_doc_empty()
        self.refresh_docs()
        self._reload_tags()

    def cmd_restore_doc(self):
        doc_id = self._selected_doc()
        if not doc_id:
            return
        self.vault.restore_document(doc_id)
        self.refresh_docs()
        self._reload_tags()
        self.set_status("Document restauré.")

    def cmd_save_note(self):
        doc_id = self._selected_doc() or self.current_doc
        if not doc_id:
            return
        self.db.update_notes(doc_id, self.txt_notes.get("1.0", "end").strip())
        self.db.set_tags(doc_id, self.entry_tags.get())
        self.refresh_docs()
        self._reload_tags()
        self.set_status("Note et étiquettes enregistrées : elles seront retrouvées par la recherche.")

    def _show_doc_empty(self):
        self.txt_notes.delete("1.0", "end")
        self.entry_tags.delete(0, "end")
        self._preview_img = None
        self.lbl_image.configure(image="")
        self.txt_preview.configure(state="normal")
        self.txt_preview.delete("1.0", "end")
        self.txt_preview.configure(state="disabled")

    def _tree_popup(self, event):
        iid = self.tree.identify_row(event.y)
        menu = tk.Menu(self, tearoff=0)
        self._menus.append(menu)
        if iid and iid != "vide":
            self.tree.selection_set(iid)
            node_id = self._iid_node.get(iid)
            node = self.db.get_node(node_id) if node_id else None
            if node and node["type"] == "classeur":
                menu.add_command(label="Nouveau classeur…", command=self.cmd_new_classeur)
                menu.add_separator()
            if node:
                in_trash = self.vault.in_trash(node_id)
                if in_trash:
                    menu.add_command(label="Restaurer à sa place d'origine", command=self.cmd_restore_node)
                    menu.add_command(label="Supprimer définitivement…", command=self.cmd_delete_node)
                else:
                    menu.add_command(label="Nouveau sous-dossier…", command=self.cmd_new_dossier)
                    menu.add_command(label="Renommer…", command=self.cmd_rename_node)
                    menu.add_command(label="Changer la couleur…", command=lambda: self.cmd_change_style(True))
                    menu.add_command(label="Changer la forme…", command=lambda: self.cmd_change_style(False))
                    menu.add_command(label="Ouvrir dans l'explorateur", command=lambda: open_path(self.vault.node_abs_path(node)))
                    menu.add_command(label="Exporter en ZIP…", command=self.cmd_export_zip)
                    menu.add_command(label="Fusionner les PDF en un seul…", command=self.cmd_merge_pdf)
                    menu.add_separator()
                    menu.add_command(label="Mettre à la corbeille…", command=self.cmd_delete_node)
            else:
                menu.add_command(label="Nouveau classeur…", command=self.cmd_new_classeur)
        else:
            menu.add_command(label="Nouveau classeur…", command=self.cmd_new_classeur)
        menu.tk_popup(event.x_root, event.y_root)

    def _docs_popup(self, event):
        iid = self.docs.identify_row(event.y)
        menu = tk.Menu(self, tearoff=0)
        self._menus.append(menu)
        if iid:
            self.docs.selection_set(iid)
            if iid.startswith("n"):
                menu.add_command(label="Ouvrir ce dossier", command=lambda: self.open_node(int(iid[1:])))
            else:
                doc_id = int(iid[1:]) if iid.startswith("d") else int(iid)
                if self.vault.document_in_trash(doc_id):
                    menu.add_command(label="Restaurer à sa place d'origine", command=self.cmd_restore_doc)
                    menu.add_command(label="Supprimer définitivement…", command=self.cmd_delete_doc)
                else:
                    menu.add_command(label="Ouvrir le fichier", command=self.cmd_open_doc)
                    menu.add_command(label="Ouvrir le dossier contenant", command=self.cmd_open_parent_folder)
                    menu.add_command(label="Imprimer avec aperçu…", command=self.cmd_print)
                    menu.add_command(label="Extraire le texte (recherche)", command=self.cmd_analyze_doc)
                    menu.add_separator()
                    menu.add_command(label="Déplacer vers…", command=self.cmd_move_doc_dialog)
                    menu.add_command(label="Mettre à la corbeille…", command=self.cmd_delete_doc)
        menu.tk_popup(event.x_root, event.y_root)

    def _drag_start(self, event):
        iid = self.docs.identify_row(event.y)
        self._drag_doc = iid if iid and (iid.isdigit() or iid.startswith("d")) else None
        self._drag_xy = (event.x, event.y)

    def _drag_motion(self, event):
        if self._drag_doc and self._drag_xy:
            if abs(event.x - self._drag_xy[0]) + abs(event.y - self._drag_xy[1]) > 12:
                self.set_status("Relâchez sur un dossier de l'arbre pour y déplacer le document.")

    def _drag_release(self, event):
        if not self._drag_doc:
            return
        doc_iid = self._drag_doc
        self._drag_doc = None
        w = self.winfo_containing(event.x_root, event.y_root)
        if w is not None and str(w) == str(self.tree):
            y = event.y_root - self.tree.winfo_rooty()
            target = self.tree.identify_row(y)
            node_id = self._iid_node.get(target)
            if node_id:
                doc_id = int(doc_iid[1:]) if doc_iid.startswith("d") else int(doc_iid)
                self._move_doc_to(doc_id, node_id)

    def _move_doc_to(self, doc_id, node_id):
        import os as _os

        from .vault import unique_file_name

        doc = self.db.get_document(doc_id)
        if doc is None or int(doc["node_id"]) == node_id:
            return
        node = self.db.get_node(node_id)
        if node is None:
            return
        src = self.vault.document_abs_path(doc)
        dest_dir = self.vault.node_abs_path(node)
        _os.makedirs(str(dest_dir), exist_ok=True)
        fs_name = unique_file_name(dest_dir, doc["name"])
        dest = dest_dir / fs_name
        try:
            _os.rename(str(src), str(dest))
        except OSError as exc:
            messagebox.showerror("Déplacement impossible", str(exc))
            return
        self.db.execute(
            "UPDATE documents SET node_id = ?, relpath = ? WHERE id = ?",
            (node_id, node["relpath"] + "/" + fs_name, doc_id),
        )
        self.set_status("Document déplacé dans « %s »." % node["name"])
        self.refresh_docs()

    def cmd_move_doc_dialog(self):
        doc_ids = self._selected_docs()
        if not doc_ids:
            return
        node_id = self._pick_node("Déplacer %d document(s) vers…" % len(doc_ids))
        if node_id:
            for doc_id in doc_ids:
                self._move_doc_to(doc_id, node_id)
            self.set_status("%d document(s) déplacé(s)." % len(doc_ids))

    def _pick_node(self, title):
        win = tk.Toplevel(self)
        win.title(title)
        win.transient(self)
        result = {"id": None}
        tr = ttk.Treeview(win, height=16)
        tr.pack(fill="both", expand=True, padx=8, pady=8)

        def insert(parent_iid, parent_id):
            for node in list_children(self.db, parent_id, "nom"):
                if node["hidden"]:
                    continue
                iid = str(node["id"])
                tr.insert(parent_iid, "end", iid=iid, text=node["name"])
                insert(iid, node["id"])

        insert("", None)

        def _ok():
            sel = tr.selection()
            if sel:
                result["id"] = int(sel[0])
            win.destroy()

        tr.bind("<Double-1>", lambda e: _ok())
        ttk.Button(win, text="OK", command=_ok).pack(pady=6)
        ttk.Button(win, text="Annuler", command=win.destroy).pack(pady=6)
        win.grab_set()
        win.wait_window()
        return result["id"]

    def _on_os_drop(self, event):
        import re as _re

        data = event.data or ""
        paths = []
        for m in _re.finditer(r"\{([^}]*)\}|(\S+)", data):
            p = m.group(1) or m.group(2)
            if p:
                paths.append(p)
        if not paths:
            return
        if self.current_node is None:
            messagebox.showinfo("Choisissez un dossier", "Sélectionnez d'abord un dossier à gauche.")
            return
        self.job_queue.put(("import_files", self.current_node, paths))
        self.set_status("Ajout de %d fichier(s) en cours…" % len(paths))

    def cmd_print(self):
        doc_id = self._selected_doc() or self.current_doc
        if not doc_id:
            return
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        path = self.vault.document_abs_path(doc)
        win = tk.Toplevel(self)
        win.title("Aperçu avant impression — %s" % doc["name"])
        win.geometry("640x560")
        ttk.Label(win, text="Aperçu avant impression : « %s »" % doc["name"], style="Gros.TLabel").pack(anchor="w", padx=10, pady=6)
        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=10, pady=4)
        img = preview.document_preview(path, self.cache)
        if img:
            try:
                self._print_img = tk.PhotoImage(file=img)
                lbl = ttk.Label(body, image=self._print_img)
                lbl.pack()
            except tk.TclError:
                img = None
        if not img:
            txt = tk.Text(body, wrap="word")
            txt.pack(fill="both", expand=True)
            content = preview.text_preview(path, 20000)
            txt.insert("1.0", content or "(Aucun aperçu texte pour ce format : l'impression utilisera le logiciel par défaut.)")
            txt.configure(state="disabled")
        btns = ttk.Frame(win)
        btns.pack(fill="x", padx=10, pady=8)
        ttk.Button(btns, text="Imprimer…", command=lambda: print_file(path)).pack(side="left", padx=4)
        ttk.Button(btns, text="Fermer", command=win.destroy).pack(side="left", padx=4)

    def cmd_export_zip(self):
        node_id = self._selected_node()
        if not node_id:
            return
        node = self.db.get_node(node_id)
        out = filedialog.asksaveasfilename(
            title="Exporter en ZIP", defaultextension=".zip",
            initialfile=(node["name"] or "export") + ".zip",
            filetypes=[("Archive ZIP", "*.zip")])
        if not out:
            return
        try:
            n = self.vault.export_zip(node_id, out)
        except VaultError as exc:
            messagebox.showerror("Export impossible", str(exc))
            return
        self.set_status("Export ZIP terminé : %d fichier(s) dans %s" % (n, out))
        if messagebox.askyesno("Export terminé", "Export terminé : %d fichier(s).\nOuvrir le dossier de destination ?" % n):
            open_path(Path(out).parent)

    def cmd_merge_pdf(self):
        node_id = self._selected_node()
        if not node_id:
            return
        node = self.db.get_node(node_id)
        out = filedialog.asksaveasfilename(
            title="Fusionner les PDF", defaultextension=".pdf",
            initialfile=(node["name"] or "fusion") + ".pdf",
            filetypes=[("PDF", "*.pdf")])
        if not out:
            return
        try:
            n = self.vault.merge_pdfs(node_id, out)
        except VaultError as exc:
            messagebox.showerror("Fusion impossible", str(exc))
            return
        self.set_status("PDF fusionnés : %d document(s) → %s" % (n, out))

    def cmd_stats(self):
        stats = self.db.stats()
        win = tk.Toplevel(self)
        win.title("Statistiques de mes documents")
        win.geometry("640x540")
        txt = tk.Text(win, wrap="word", height=4, padx=10, pady=8)
        txt.pack(fill="x")
        txt.insert("1.0", "%d document(s), %s au total, répartis dans %d classeur(s)." % (
            stats["total_count"], format_size(stats["total_size"]), len(stats["per_root"])))
        txt.configure(state="disabled")
        canvas = tk.Canvas(win, bg="white", height=400)
        canvas.pack(fill="both", expand=True, padx=10, pady=6)
        max_size = max([r["size"] for r in stats["per_root"]] or [1]) or 1
        y = 16
        canvas.create_text(10, y, anchor="w", text="Par classeur", font=(FONT_FAMILY, 11, "bold"), fill="black")
        y += 26
        bar_max = 360
        for r in stats["per_root"]:
            w = max(4, int(bar_max * r["size"] / max_size))
            canvas.create_text(10, y, anchor="w", text=r["name"][:28], fill="black")
            canvas.create_rectangle(190, y - 7, 190 + w, y + 7, fill="#3b82f6", outline="")
            canvas.create_text(196 + w, y, anchor="w", text="%s (%d)" % (format_size(r["size"]), r["count"]), fill="black")
            y += 22
        y += 12
        canvas.create_text(10, y, anchor="w", text="Par type de fichier (8 premiers)", font=(FONT_FAMILY, 11, "bold"), fill="black")
        y += 26
        max_ext = max([v[1] for v in stats["top_exts"]] or [1]) or 1
        for ext, (count, size) in stats["top_exts"]:
            w = max(4, int(bar_max * size / max_ext))
            canvas.create_text(10, y, anchor="w", text=ext, fill="black")
            canvas.create_rectangle(190, y - 7, 190 + w, y + 7, fill="#22c55e", outline="")
            canvas.create_text(196 + w, y, anchor="w", text="%s (%d)" % (format_size(size), count), fill="black")
            y += 22

    def cmd_coffre_create(self):
        if not coffre.coffre_available():
            messagebox.showerror("Module manquant",
                                 "Installez d'abord le module optionnel : pip install pyzipper")
            return
        pwd = ask_text(self, "Coffre chiffré", "Mot de passe du coffre :", show="*")
        if not pwd:
            return
        pwd2 = ask_text(self, "Coffre chiffré", "Confirmez le mot de passe :", show="*")
        if pwd != pwd2:
            messagebox.showerror("Coffre chiffré", "Les deux mots de passe ne correspondent pas.")
            return
        out = filedialog.asksaveasfilename(title="Créer le coffre chiffré", defaultextension=".zip",
                                           initialfile="coffre-classeur.zip",
                                           filetypes=[("Coffre chiffré AES", "*.zip")])
        if not out:
            return
        try:
            n = coffre.create_coffre([self.vault.root, self.db.path], out, pwd)
        except (RuntimeError, ValueError) as exc:
            messagebox.showerror("Coffre chiffré", str(exc))
            return
        self.set_status("Coffre chiffré créé (%d fichiers) : %s — conservez le mot de passe." % (n, out))

    def cmd_coffre_restore(self):
        if not coffre.coffre_available():
            messagebox.showerror("Module manquant",
                                 "Installez d'abord le module optionnel : pip install pyzipper")
            return
        src = filedialog.askopenfilename(title="Ouvrir un coffre chiffré", filetypes=[("Coffre chiffré AES", "*.zip")])
        if not src:
            return
        pwd = ask_text(self, "Coffre chiffré", "Mot de passe du coffre :", show="*")
        if not pwd:
            return
        dest = filedialog.askdirectory(title="Dossier de restauration")
        if not dest:
            return
        try:
            n = coffre.open_coffre(src, pwd, dest)
        except (RuntimeError, ValueError) as exc:
            messagebox.showerror("Coffre chiffré", str(exc))
            return
        self.set_status("Coffre restauré : %d fichiers dans %s" % (n, dest))

    def cmd_lock_set(self):
        pwd = ask_text(self, "Verrouillage", "Mot de passe pour verrouiller GribouilleGED :", show="*")
        if not pwd:
            return
        pwd2 = ask_text(self, "Verrouillage", "Confirmez le mot de passe :", show="*")
        if pwd != pwd2:
            messagebox.showerror("Verrouillage", "Les deux mots de passe ne correspondent pas.")
            return
        salt, digest = coffre.hash_password(pwd)
        self.cfg["lock_salt"] = salt
        self.cfg["lock_hash"] = digest
        save_config(self.cfg)
        self.set_status("GribouilleGED verrouillé : mot de passe demandé au prochain démarrage.")

    def cmd_lock_remove(self):
        if not self.cfg.get("lock_hash"):
            return
        pwd = ask_text(self, "Retirer le verrouillage", "Mot de passe actuel :", show="*")
        if not pwd or not coffre.verify_password(pwd, self.cfg.get("lock_salt", ""), self.cfg["lock_hash"]):
            messagebox.showerror("Verrouillage", "Mot de passe incorrect.")
            return
        self.cfg["lock_salt"] = None
        self.cfg["lock_hash"] = None
        save_config(self.cfg)
        self.set_status("Verrouillage retiré.")

    def cmd_search_advanced(self):
        win = tk.Toplevel(self)
        win.title("Recherche avancée")
        win.transient(self)
        win.resizable(False, False)
        result = {"ok": False}
        ttk.Label(win, text="Texte recherché :").grid(row=0, column=0, sticky="w", padx=10, pady=6)
        e_q = ttk.Entry(win, width=34)
        e_q.insert(0, self.entry_search.get() if not self.entry_search.get().startswith("un nom") else "")
        e_q.grid(row=0, column=1, padx=10, pady=6)
        ttk.Label(win, text="Type de fichier :").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        c_ext = ttk.Combobox(win, state="readonly", width=31, values=["Tous les types"] + list_extensions(self.db))
        c_ext.set("Tous les types")
        c_ext.grid(row=1, column=1, padx=10, pady=6)
        ttk.Label(win, text="Période :").grid(row=2, column=0, sticky="w", padx=10, pady=6)
        c_per = ttk.Combobox(win, state="readonly", width=31, values=[p[0] for p in PERIODS])
        c_per.set(PERIODS[0][0])
        c_per.grid(row=2, column=1, padx=10, pady=6)

        def _ok():
            result["ok"] = True
            result["q"] = e_q.get().strip()
            result["ext"] = None if c_ext.get() == "Tous les types" else c_ext.get()
            days = dict((p[0], p[1]) for p in PERIODS)[c_per.get()]
            result["since"] = None
            if days:
                from datetime import datetime, timedelta, timezone
                result["since"] = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
            win.destroy()

        ttk.Button(win, text="Rechercher", command=_ok).grid(row=3, column=0, padx=10, pady=10)
        ttk.Button(win, text="Annuler", command=win.destroy).grid(row=3, column=1, padx=10, pady=10)
        win.grab_set()
        win.wait_window()
        if not result.get("ok"):
            return
        q = result["q"]
        if q:
            self._push_history(q)
            self.entry_search.delete(0, "end")
            self.entry_search.insert(0, q)
        self.mode = "search"
        self._set_doc_columns("search")
        self.docs.delete(*self.docs.get_children())
        docs = search_documents(self.db, q or "a", ext=result["ext"], since=result["since"]) if q else []
        if not q:
            docs = self.db.query(
                "SELECT d.id, d.name, d.ext, d.size, d.file_date, d.added_at, d.notes, d.analyse_ok, d.tags,"
                " d.node_id, n.name AS node_name, n.relpath AS node_relpath, '' AS extrait"
                " FROM documents d JOIN nodes n ON n.id = d.node_id WHERE 1=1"
                + (" AND d.ext = '%s'" % result["ext"] if result["ext"] else "")
                + (" AND d.file_date >= '%s'" % result["since"] if result["since"] else "")
                + " ORDER BY d.file_date DESC LIMIT 300")
        nodes = search_nodes(self.db, q) if q else []
        for node in nodes:
            iid = "n%d" % node["id"]
            parent = self.db.get_node(node["parent_id"]) if node["parent_id"] else None
            self.docs.insert("", "end", iid=iid, values=(
                "Dossier", node["name"], (parent["name"] + " / ") if parent else "(racine)",
                format_date(node["updated_at"]), ""))
        for doc in docs:
            iid = "d%d" % doc["id"]
            self.docs.insert("", "end", iid=iid, values=(
                "Document", doc["name"], doc["node_name"] + " / " + doc["name"],
                format_date(doc["file_date"]), (doc["extrait"] or "")[:120] if "extrait" in doc.keys() else ""))
        self.lbl_path.configure(text="Recherche avancée : %d document(s), %d dossier(s)" % (len(docs), len(nodes)))
        self.set_status("Recherche terminée.")

    def cmd_export_csv(self):
        out = filedialog.asksaveasfilename(title="Exporter la liste des documents (CSV)",
                                           defaultextension=".csv", initialfile="liste-documents.csv",
                                           filetypes=[("CSV (Excel)", "*.csv")])
        if not out:
            return
        n = self.db.export_index_csv(out)
        self.set_status("Export CSV terminé : %d documents dans %s" % (n, out))
        if messagebox.askyesno("Export terminé", "Export terminé : %d documents.\nOuvrir le dossier ?" % n):
            open_path(Path(out).parent)

    def cmd_integrity(self):
        self.job_queue.put(("integrity",))
        self.set_status("Vérification de l'intégrité en cours…")

    def cmd_options(self):
        win = tk.Toplevel(self)
        win.title("Options")
        win.transient(self)
        win.resizable(False, False)
        ttk.Label(win, text="Sauvegarde automatique", style="Gros.TLabel").grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 2))
        v_enabled = tk.BooleanVar(value=bool(self.cfg.get("backup_enabled", True)))
        ttk.Checkbutton(win, text="Activer la sauvegarde automatique", variable=v_enabled).grid(row=1, column=0, columnspan=3, sticky="w", padx=10)
        ttk.Label(win, text="Toutes les").grid(row=2, column=0, sticky="e", padx=10, pady=4)
        v_min = tk.IntVar(value=int(self.cfg.get("backup_minutes", 10) or 10))
        tk.Spinbox(win, from_=1, to=1440, textvariable=v_min, width=6).grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(win, text="minutes (défaut : 10)").grid(row=2, column=2, sticky="w", padx=4, pady=4)
        ttk.Label(win, text="Conserver").grid(row=3, column=0, sticky="e", padx=10, pady=4)
        v_keep = tk.IntVar(value=int(self.cfg.get("backup_keep", 10) or 10))
        tk.Spinbox(win, from_=1, to=100, textvariable=v_keep, width=6).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Label(win, text="sauvegardes").grid(row=3, column=2, sticky="w", padx=4, pady=4)
        ttk.Button(win, text="Sauvegarder maintenant", command=lambda: self.job_queue.put(("backup",))).grid(row=4, column=0, columnspan=2, sticky="w", padx=10, pady=6)
        ttk.Button(win, text="Ouvrir le dossier des sauvegardes",
                   command=lambda: open_path(backup.backup_root_dir(cfgmod.config_dir()))).grid(row=4, column=2, sticky="e", padx=10, pady=6)
        ttk.Separator(win, orient="horizontal").grid(row=5, column=0, columnspan=3, sticky="ew", padx=10, pady=8)
        ttk.Label(win, text="Corbeille", style="Gros.TLabel").grid(row=6, column=0, columnspan=3, sticky="w", padx=10, pady=(2, 2))
        ttk.Label(win, text="Vider automatiquement après").grid(row=7, column=0, sticky="e", padx=10, pady=4)
        v_days = tk.IntVar(value=int(self.cfg.get("trash_days", 30) or 0))
        tk.Spinbox(win, from_=0, to=365, textvariable=v_days, width=6).grid(row=7, column=1, sticky="w", pady=4)
        ttk.Label(win, text="jours (0 = jamais)").grid(row=7, column=2, sticky="w", padx=4, pady=4)

        def _ok():
            self.cfg["backup_enabled"] = bool(v_enabled.get())
            self.cfg["backup_minutes"] = max(1, int(v_min.get()))
            self.cfg["backup_keep"] = max(1, int(v_keep.get()))
            self.cfg["trash_days"] = max(0, int(v_days.get()))
            save_config(self.cfg)
            self._schedule_backup()
            win.destroy()

        ttk.Button(win, text="OK", command=_ok).grid(row=8, column=0, padx=10, pady=10)
        ttk.Button(win, text="Annuler", command=win.destroy).grid(row=8, column=1, padx=10, pady=10)
        win.grab_set()
        win.wait_window()

    def cmd_guide(self):
        win = tk.Toplevel(self)
        win.title("Guide rapide")
        win.geometry("640x480")
        txt = tk.Text(win, wrap="word", padx=12, pady=12)
        txt.pack(fill="both", expand=True)
        txt.insert("1.0", GUIDE)
        txt.configure(state="disabled")

    def cmd_open_parent_folder(self):
        doc_id = self._selected_doc() or self.current_doc
        if not doc_id:
            return
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        node = self.db.get_node(doc["node_id"])
        if node is not None:
            open_path(self.vault.node_abs_path(node))

    def cmd_about(self):
        ocr_status = "Oui" if ocr.available() else "Non (installez Tesseract pour chercher dans les images et scans)"
        messagebox.showinfo(
            "À propos de GribouilleGED",
            "GribouilleGED version %s\n\nUn classeur numérique simple, en français, pour ranger vos documents.\n\n"
            "Dossier de stockage : %s\nRecherche dans les scans (OCR) : %s" % (__version__, self.vault.root, ocr_status),
        )

    def _worker_loop(self):
        while True:
            job = self.job_queue.get()
            if job is None:
                return
            kind = job[0]
            try:
                if kind == "analyze":
                    n = ocr.analyze_document(self.db, self.vault.root, job[1])
                    self.result_queue.put(("analyzed", job[1], n))
                elif kind == "import_files":
                    node_id, paths = job[1], job[2]
                    ids = []
                    dups = []
                    suggestions = []
                    for i, p in enumerate(paths, 1):
                        self.result_queue.put(("progress", i, len(paths), Path(p).name))
                        doc = self.vault.import_file(node_id, p)
                        ids.append(int(doc["id"]))
                        for dup in self.db.find_duplicate(doc["sha256"], doc["size"], exclude_id=doc["id"]):
                            dups.append((doc["name"], dup["name"], dup["node_name"]))
                        sugg = suggest_node_for(self.db, doc)
                        if sugg is not None and int(sugg["id"]) != node_id:
                            suggestions.append((int(doc["id"]), int(sugg["id"]), sugg["name"]))
                    self.result_queue.put(("import_done", node_id, len(ids), 0, ids, dups, suggestions))
                elif kind == "import_tree":
                    node_id, path = job[1], job[2]

                    def progress(i, total, f):
                        self.result_queue.put(("progress", i, total, Path(f).name))

                    done, skipped = self.vault.import_tree(node_id, path, progress)
                    node_ids = [int(r["id"]) for r in self.db.subtree(node_id)]
                    ph = ",".join("?" * len(node_ids))
                    ids = [int(r["id"]) for r in self.db.query(
                        "SELECT id FROM documents WHERE node_id IN (%s)" % ph, node_ids)]
                    self.result_queue.put(("import_done", node_id, done, skipped, ids, [], []))
                elif kind == "preview":
                    doc = self.db.get_document(job[1])
                    img = None
                    if doc is not None:
                        img = preview.document_preview(self.vault.document_abs_path(doc), self.cache)
                    self.result_queue.put(("preview_done", job[1], img))
                elif kind == "backup":
                    dest = backup.do_backup(
                        self.vault.root, self.db.path,
                        backup.backup_root_dir(cfgmod.config_dir()),
                        keep=int(self.cfg.get("backup_keep", 10) or 10),
                    )
                    self.result_queue.put(("backup_done", str(dest)))
                elif kind == "integrity":
                    total = 0
                    bad = []
                    for doc in self.db.list_hashed_documents():
                        total += 1
                        p = self.vault.root / doc["relpath"]
                        if not os.path.exists(str(p)):
                            bad.append((doc["name"], "fichier absent"))
                            continue
                        try:
                            if sha256_file(p) != doc["sha256"]:
                                bad.append((doc["name"], "contenu modifié"))
                        except OSError:
                            bad.append((doc["name"], "illisible"))
                    self.result_queue.put(("integrity_done", total, bad))
            except Exception as exc:
                self.result_queue.put(("error", kind, str(exc)))

    def _poll_results(self):
        try:
            while True:
                msg = self.result_queue.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    self.set_status("Import en cours : %d/%d — %s" % (msg[1], msg[2], msg[3]))
                elif kind == "import_done":
                    node_id, done, skipped, ids, dups, sugg = msg[1], msg[2], msg[3], msg[4], msg[5], msg[6]
                    self.set_status("Import terminé : %d fichier(s)%s." % (done, ", %d ignoré(s) (trop profond)" % skipped if skipped else ""))
                    for doc_id in ids:
                        self.job_queue.put(("analyze", doc_id))
                    if dups:
                        detail = "\n".join("• « %s » ressemble à « %s » (dans %s)" % d for d in dups[:10])
                        messagebox.showinfo("Doublons détectés",
                                            "%d doublon(s) détecté(s) (même contenu) :\n%s" % (len(dups), detail))
                    if sugg:
                        by_node = {}
                        for doc_id, nid, nname in sugg:
                            by_node.setdefault((nid, nname), []).append(doc_id)
                        for (nid, nname), doc_ids in by_node.items():
                            if messagebox.askyesno("Suggestion de classement",
                                                   "Déplacer %d fichier(s) vers le dossier « %s » ?" % (len(doc_ids), nname)):
                                for doc_id in doc_ids:
                                    self._move_doc_to(doc_id, nid)
                    self.refresh_tree()
                    self._reload_tags()
                    self.open_node(node_id)
                elif kind == "backup_done":
                    self.set_status("Sauvegarde automatique effectuée : %s" % msg[1])
                elif kind == "integrity_done":
                    total, bad = msg[1], msg[2]
                    if bad:
                        detail = "\n".join("• %s : %s" % b for b in bad[:10])
                        messagebox.showwarning("Vérification d'intégrité",
                                               "%d fichier(s) sur %d vérifiés posent problème :\n%s" % (len(bad), total, detail))
                    else:
                        messagebox.showinfo("Vérification d'intégrité",
                                            "Tous les fichiers sont intacts (%d vérifiés)." % total)
                elif kind == "preview_done":
                    if msg[1] == self.current_doc and msg[2]:
                        try:
                            self._preview_img = tk.PhotoImage(file=msg[2])
                            self.lbl_image.configure(image=self._preview_img)
                            self.set_status("Aperçu prêt.")
                        except tk.TclError:
                            pass
                elif kind == "analyzed":
                    self.refresh_docs()
                    self.set_status("Texte extrait (%d caractères) : le document est maintenant cherchable." % msg[2])
                elif kind == "error":
                    self.set_status("Problème : %s (%s)" % (msg[2], msg[1]))
        except queue.Empty:
            pass
        self.after(200, self._poll_results)

    def _on_close(self):
        self.cfg["last_node"] = self.current_node
        try:
            save_config(self.cfg)
        except OSError:
            pass
        self.job_queue.put(None)
        self.db.close()
        self.destroy()


GUIDE = """Bienvenue dans GribouilleGED !

CLASSER
- « Nouveau classeur… » crée un grand classeur (niveau 1).
- Clic droit sur un dossier → « Nouveau sous-dossier… » : vous pouvez aller
  jusqu'à 7 niveaux de profondeur.
- Clic droit encore : renommer, changer la couleur ou la forme du dossier.

AJOUTER DES FICHIERS
- Sélectionnez un dossier à gauche, puis « Ajouter des fichiers… »
  (ou Ctrl+O). « Ajouter un dossier… » importe un dossier entier.
- Glissez-déposez aussi des fichiers depuis l'explorateur sur un dossier.
- Tous les formats de fichiers sont acceptés ; PDF, Word, OpenDocument,
  images et texte sont en plus recherchables et prévisualisés.
- Les doublons (même contenu) sont signalés à l'import.

IMPRIMER
- Bouton « Imprimer… » : fenêtre d'aperçu avant impression, puis impression
  via l'imprimante par défaut du système.

CORBEILLE
- « Supprimer » envoie à la corbeille (menu Affichage → Corbeille) :
  restaurez ou supprimez définitivement depuis là.

ÉTIQUETTES
- Ajoutez des étiquettes sur un document (ex. : impôt, urgent) puis filtrez
  la liste avec le menu « Étiquette ». Les étiquettes sont cherchables.

RECHERCHER
- Tapez dans la barre en haut : nom de fichier, mot dans une note, ou texte
  extrait d'un scan (OCR avec Tesseract).
- La recherche ignore les accents : « impot » trouve « impôt ».

APERÇU ET NOTES
- Cliquez sur un document : aperçu à droite (image, première page du PDF…).
- Ajoutez une note personnelle sous l'aperçu : elle est cherchable.

TRIER ET AFFICHAGE
- Menu Affichage : par nom, par date, 15 derniers dossiers ouverts, corbeille,
  thème clair/sombre, et statistiques (taille par classeur et par type).
- Clic droit sur un dossier : exporter en ZIP, fusionner les PDF…

ACCESSIBILITÉ
- En bas à droite, le curseur « Taille du texte » grossit toutes les lettres
  (de 70 % à 200 %).

SAUVEGARDE AUTOMATIQUE
- Fichier → Options : copie horodatée de tout le classeur toutes les
  10 minutes par défaut (modifiable), dans le dossier « sauvegardes ».

RECHERCHE AVANCÉE
- Bouton « Avancée… » : filtrez par type de fichier et par période.
- L'historique des 10 dernières recherches est à côté de la barre.

INTÉGRITÉ
- Fichier → « Vérifier l'intégrité des fichiers… » : revérifie chaque
  fichier grâce à son empreinte et signale ceux qui ont changé.

ASTUCES
- F1 : afficher/masquer le volet d'aide à droite.
- Ctrl+F : aller à la recherche.  F5 : actualiser.  Suppr : mettre à la
  corbeille.  F2 : renommer le dossier sélectionné.
- Glissez un document de la liste sur un dossier de l'arbre pour le déplacer.
- Ctrl+clic dans la liste : sélectionner plusieurs documents d'un coup.
"""


def main() -> int:
    cfg = load_config()
    if cfg.get("lock_hash"):
        root = tk.Tk()
        root.withdraw()
        for _attempt in range(3):
            pwd = simpledialog.askstring("GribouilleGED verrouillé", "Mot de passe :", show="*", parent=root)
            if pwd is None:
                root.destroy()
                return 1
            if coffre.verify_password(pwd, cfg.get("lock_salt", ""), cfg["lock_hash"]):
                break
            messagebox.showerror("GribouilleGED verrouillé", "Mot de passe incorrect.", parent=root)
        else:
            root.destroy()
            return 1
        root.destroy()
    vault_root = Path(cfg["vault"])
    vault_root.mkdir(parents=True, exist_ok=True)
    cache = default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    db = GedDB(db_path())
    app = ClasseurApp(cfg, db, vault_root, cache)
    app.mainloop()
    return 0
