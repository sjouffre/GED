from __future__ import annotations

import base64
import platform
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from . import __version__, ocr, preview
from .config import MAX_ZOOM, MIN_ZOOM, cache_dir as default_cache_dir, db_path, load_config, save_config
from .db import GedDB
from .icons import PALETTE, SHAPES, folder_png_bytes
from .search import format_date, format_size, list_children, recent_nodes, search_documents, search_nodes
from .vault import MAX_DEPTH, BadTypeError, DepthError, DuplicateNameError, Vault, VaultError, open_path

FONT_FAMILY = "Segoe UI" if platform.system() == "Windows" else "DejaVu Sans"

VIEWS = [("Par nom (A → Z)", "nom"), ("Par date", "date"), ("15 derniers dossiers ouverts", "recents")]
DOC_SORTS = [("Par date", "date"), ("Par nom (A → Z)", "nom")]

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


def ask_text(parent, title, label, initial=""):
    win = tk.Toplevel(parent)
    win.title(title)
    win.transient(parent)
    win.resizable(False, False)
    result = {"value": None}
    ttk.Label(win, text=label).grid(row=0, column=0, columnspan=2, padx=10, pady=8, sticky="w")
    entry = ttk.Entry(win, width=36)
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


class ClasseurApp(tk.Tk):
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
        self._icons = {}
        self._iid_node = {}
        self._preview_img = None
        self.job_queue = queue.Queue()
        self.result_queue = queue.Queue()
        self._menus = []
        self.title("Classeur — mes documents bien rangés")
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
        self.apply_zoom()
        self._bind_keys()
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
        self.protocol("WM_DELETE_WINDOW", self._on_close)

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
        m_fichier.add_command(label="Quitter", accelerator="Ctrl+Q", command=self._on_close)
        menubar.add_cascade(label="Fichier", menu=m_fichier)
        m_aff = tk.Menu(menubar, tearoff=0)
        self.view_var = tk.StringVar(value=dict(VIEWS)[self.sort_mode])
        for label, key in VIEWS:
            m_aff.add_radiobutton(label=label, variable=self.view_var, value=label,
                                  command=lambda k=key: self.set_sort_mode(k))
        m_aff.add_separator()
        m_aff.add_command(label="Actualiser", accelerator="F5", command=self.refresh_all)
        menubar.add_cascade(label="Affichage", menu=m_aff)
        m_aide = tk.Menu(menubar, tearoff=0)
        m_aide.add_command(label="Guide rapide", command=self.cmd_guide)
        m_aide.add_command(label="À propos de Classeur", command=self.cmd_about)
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
        ttk.Button(bar, text="Tout voir", command=self.reset_view).pack(side="left", padx=4)
        ttk.Label(bar, text="  Voir :").pack(side="left", padx=(16, 2))
        self.view_menu = tk.OptionMenu(bar, self.view_var, *[l for l, _ in VIEWS],
                                       command=lambda _v: self.set_sort_mode(dict(VIEWS)[self.view_var.get()]))
        self.view_menu.pack(side="left")

    def _clear_placeholder(self, _event):
        if self.entry_search.get().startswith("un nom de document"):
            self.entry_search.delete(0, "end")

    def _build_main(self):
        pane = ttk.PanedWindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=6, pady=4)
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
        ttk.Button(btns, text="Extraire le texte", command=self.cmd_analyze_doc).pack(side="left", padx=2)
        ttk.Button(btns, text="Supprimer", command=self.cmd_delete_doc).pack(side="left", padx=2)
        ttk.Label(btns, text="  Trier :").pack(side="left", padx=(14, 2))
        self.doc_sort_var = tk.StringVar(value=dict(DOC_SORTS)[self.doc_sort])
        om = tk.OptionMenu(btns, self.doc_sort_var, *[l for l, _ in DOC_SORTS],
                           command=lambda _v: self.set_doc_sort(dict(DOC_SORTS)[self.doc_sort_var.get()]))
        om.pack(side="left")
        list_frame = ttk.Frame(top)
        list_frame.pack(fill="both", expand=True, padx=4, pady=4)
        self.docs = ttk.Treeview(list_frame, selectmode="browse")
        sb2 = ttk.Scrollbar(list_frame, orient="vertical", command=self.docs.yview)
        self.docs.configure(yscrollcommand=sb2.set)
        self.docs.pack(side="left", fill="both", expand=True)
        sb2.pack(side="right", fill="y")
        self.docs.bind("<<TreeviewSelect>>", self._on_doc_select)
        self.docs.bind("<Double-1>", self._on_doc_double)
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
        ttk.Button(rightpane, text="Enregistrer la note", command=self.cmd_save_note).pack(anchor="w", pady=4)
        self._set_doc_columns("browse")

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
            cols = ("quoi", "nom", "detail", "date")
            heads = ("", "Nom", "Emplacement", "Date")
            widths = (70, 300, 260, 110)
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
                iid = "r%d" % node["id"]
                self._iid_node[iid] = node["id"]
                self.tree.insert("", "end", iid=iid, text=node["name"],
                                 image=self.icon_for("#eab308", "Rond"))
            if not self.tree.get_children():
                self.tree.insert("", "end", iid="vide", text="Aucun dossier ouvert récemment", tags=("vide",))
            return
        self._insert_children(None)

    def _insert_children(self, parent_id):
        parent_iid = "" if parent_id is None else str(parent_id)
        for node in list_children(self.db, parent_id, self.sort_mode):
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
        for doc in self.db.list_documents(self.current_node, self.doc_sort):
            self._insert_doc_row(doc)

    def _insert_doc_row(self, doc):
        self.docs.insert("", "end", iid=str(doc["id"]), values=(
            doc["name"], format_size(doc["size"]), format_date(doc["file_date"]),
            "Oui" if doc["analyse_ok"] else "—", (doc["notes"] or "")[:60]))

    def cmd_search(self):
        q = self.entry_search.get().strip()
        if q.startswith("un nom de document"):
            q = ""
        if not q:
            self.reset_view()
            return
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
                "Document", doc["name"], doc["node_name"] + " / " + doc["name"], format_date(doc["file_date"])))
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
        self._preview_img = None
        self.lbl_image.configure(image="")
        path = self.vault.document_abs_path(doc)
        ext = doc["ext"]
        img = None
        if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".pdf", ".docx", ".doc", ".odt", ".ods", ".odp", ".pptx", ".xlsx"):
            img = preview.document_preview(path, self.cache)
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
        label = "le classeur" if node["type"] == "classeur" else "le dossier"
        if not messagebox.askyesno("Supprimer", "Voulez-vous vraiment supprimer %s « %s » et tout ce qu'il contient ?" % (label, node["name"])):
            return
        self.vault.delete_node(node_id)
        if self.current_node == node_id:
            self.current_node = None
        self.refresh_tree()
        self.refresh_docs()
        self.set_status("Supprimé.")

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
        doc_id = self._selected_doc()
        if not doc_id and self.current_doc:
            doc_id = self.current_doc
        if not doc_id:
            return
        self.job_queue.put(("analyze", doc_id))
        self.set_status("Extraction du texte en cours…")

    def cmd_delete_doc(self):
        doc_id = self._selected_doc()
        if not doc_id:
            return
        doc = self.db.get_document(doc_id)
        if not messagebox.askyesno("Supprimer", "Retirer « %s » du classeur ?\nLe fichier sera aussi supprimé du disque." % doc["name"]):
            return
        self.vault.delete_document(doc_id)
        if self.current_doc == doc_id:
            self.current_doc = None
            self._show_doc_empty()
        self.refresh_docs()
        self.set_status("Document supprimé.")

    def cmd_save_note(self):
        doc_id = self._selected_doc() or self.current_doc
        if not doc_id:
            return
        self.db.update_notes(doc_id, self.txt_notes.get("1.0", "end").strip())
        self.refresh_docs()
        self.set_status("Note enregistrée : elle sera retrouvée par la recherche.")

    def _show_doc_empty(self):
        self.txt_notes.delete("1.0", "end")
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
                menu.add_command(label="Nouveau sous-dossier…", command=self.cmd_new_dossier)
                menu.add_command(label="Renommer…", command=self.cmd_rename_node)
                menu.add_command(label="Changer la couleur…", command=lambda: self.cmd_change_style(True))
                menu.add_command(label="Changer la forme…", command=lambda: self.cmd_change_style(False))
                menu.add_command(label="Ouvrir dans l'explorateur", command=lambda: open_path(self.vault.node_abs_path(node)))
                menu.add_separator()
                menu.add_command(label="Supprimer…", command=self.cmd_delete_node)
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
                menu.add_command(label="Ouvrir le fichier", command=self.cmd_open_doc)
                menu.add_command(label="Ouvrir le dossier contenant", command=self.cmd_open_parent_folder)
                menu.add_command(label="Extraire le texte (recherche)", command=self.cmd_analyze_doc)
                menu.add_command(label="Supprimer du classeur…", command=self.cmd_delete_doc)
        menu.tk_popup(event.x_root, event.y_root)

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
            "À propos de Classeur",
            "Classeur version %s\n\nUn classeur numérique simple, en français, pour ranger vos documents.\n\n"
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
                    for i, p in enumerate(paths, 1):
                        self.result_queue.put(("progress", i, len(paths), Path(p).name))
                        doc = self.vault.import_file(node_id, p)
                        ids.append(int(doc["id"]))
                    self.result_queue.put(("import_done", node_id, len(ids), 0, ids))
                elif kind == "import_tree":
                    node_id, path = job[1], job[2]

                    def progress(i, total, f):
                        self.result_queue.put(("progress", i, total, Path(f).name))

                    done, skipped = self.vault.import_tree(node_id, path, progress)
                    ids = [int(r["id"]) for r in self.db.query(
                        "SELECT d.id FROM documents d JOIN nodes n ON n.id = d.node_id"
                        " WHERE n.id = ? OR n.parent_id = ?", (node_id, node_id))]
                    self.result_queue.put(("import_done", node_id, done, skipped, ids))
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
                    node_id, done, skipped, ids = msg[1], msg[2], msg[3], msg[4]
                    self.set_status("Import terminé : %d fichier(s)%s." % (done, ", %d ignoré(s) (trop profond)" % skipped if skipped else ""))
                    for doc_id in ids:
                        self.job_queue.put(("analyze", doc_id))
                    self.refresh_tree()
                    self.open_node(node_id)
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


GUIDE = """Bienvenue dans Classeur !

CLASSER
- « Nouveau classeur… » crée un grand classeur (niveau 1).
- Clic droit sur un dossier → « Nouveau sous-dossier… » : vous pouvez aller
  jusqu'à 7 niveaux de profondeur.
- Clic droit encore : renommer, changer la couleur ou la forme du dossier.

AJOUTER DES FICHIERS
- Sélectionnez un dossier à gauche, puis « Ajouter des fichiers… »
  (ou Ctrl+O). « Ajouter un dossier… » importe un dossier entier.
- Formats reconnus : PDF, Word, OpenDocument, images, texte…

RECHERCHER
- Tapez dans la barre en haut : nom de fichier, mot dans une note, ou texte
  extrait d'un scan (OCR avec Tesseract).
- La recherche ignore les accents : « impot » trouve « impôt ».

APERÇU ET NOTES
- Cliquez sur un document : aperçu à droite (image, première page du PDF…).
- Ajoutez une note personnelle sous l'aperçu : elle est cherchable.

TRIER
- Menu Affichage : par nom, par date, ou les 15 derniers dossiers ouverts.

ACCESSIBILITÉ
- En bas à droite, le curseur « Taille du texte » grossit toutes les lettres
  (de 70 % à 200 %).

ASTUCES
- Ctrl+F : aller à la recherche.  F5 : actualiser.  Suppr : supprimer le
  document sélectionné.  F2 : renommer le dossier sélectionné.
"""


def main() -> int:
    cfg = load_config()
    vault_root = Path(cfg["vault"])
    vault_root.mkdir(parents=True, exist_ok=True)
    cache = default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    db = GedDB(db_path())
    app = ClasseurApp(cfg, db, vault_root, cache)
    app.mainloop()
    return 0
