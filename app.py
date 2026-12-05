"""Windows desktop interface for safe batch file renaming."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from renamer import (
    FIND_REPLACE,
    MODES,
    NUMBER,
    PREFIX,
    READY,
    SUFFIX,
    UNCHANGED,
    FolderContents,
    PreviewEntry,
    RenameOptions,
    RenamePair,
    RenameTransactionError,
    apply_preview,
    build_preview,
    read_folder,
    undo_rename,
)
from windows_drop import enable_folder_drop


class FileRenamerApp:
    BG = "#f3f6fa"
    INK = "#17324d"
    MUTED = "#64758a"
    BLUE = "#2463eb"
    RED = "#b42318"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("文件批量重命名")
        self.root.geometry("1020x650")
        self.root.minsize(800, 520)
        self.root.configure(bg=self.BG)

        self.folder = tk.StringVar()
        self.rule = tk.StringVar(value=FIND_REPLACE)
        self.find_text = tk.StringVar()
        self.replace_text = tk.StringVar()
        self.rule_text = tk.StringVar()
        self.start_number = tk.StringVar(value="1")
        self.number_width = tk.StringVar(value="3")
        self.separator = tk.StringVar(value="_")
        self.keep_original = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="选择或拖入文件夹后，先检查改名预览。")
        self.summary = tk.StringVar(value="尚未选择文件夹")
        self.contents: FolderContents | None = None
        self.entries: list[PreviewEntry] = []
        self.last_rename: list[RenamePair] | None = None
        self.preview_job: str | None = None
        self.drop_adapter = None
        self.busy = False

        self._build_styles()
        self._build_ui()
        self._watch_inputs()
        self._show_rule_controls()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.update_idletasks()
        try:
            self.drop_adapter = enable_folder_drop(self.root, self._drop_folder)
        except (OSError, AttributeError) as error:
            self.status.set(f"拖放初始化失败，可使用“选择文件夹”。{error}")

    def _build_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=self.BG)
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TLabel", background=self.BG, foreground=self.INK, font=("Microsoft YaHei UI", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground=self.INK, font=("Microsoft YaHei UI", 10))
        style.configure("Muted.TLabel", background=self.BG, foreground=self.MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("CardMuted.TLabel", background="#ffffff", foreground=self.MUTED, font=("Microsoft YaHei UI", 9))
        style.configure("Title.TLabel", background="#163451", foreground="#ffffff", font=("Microsoft YaHei UI", 21, "bold"))
        style.configure("Section.TLabel", background="#ffffff", foreground=self.INK, font=("Microsoft YaHei UI", 11, "bold"))
        style.configure("TButton", font=("Microsoft YaHei UI", 10), padding=(13, 8))
        style.configure("Accent.TButton", background=self.BLUE, foreground="#ffffff", font=("Microsoft YaHei UI", 10, "bold"), padding=(18, 9))
        style.map("Accent.TButton", background=[("active", "#174ec7"), ("disabled", "#9fb4df")])
        style.configure("TEntry", padding=7, fieldbackground="#ffffff")
        style.configure("TCombobox", padding=6, fieldbackground="#ffffff")
        style.configure("Card.TCheckbutton", background="#ffffff", foreground=self.INK)
        style.configure("Treeview", rowheight=30, font=("Microsoft YaHei UI", 9), background="#ffffff", fieldbackground="#ffffff")
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"), background="#edf2f8", foreground=self.INK, padding=8)
        style.map("Treeview", background=[("selected", "#dceaff")], foreground=[("selected", self.INK)])

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg="#163451", height=66)
        header.pack(fill="x")
        header.pack_propagate(False)
        ttk.Label(header, text="文件批量重命名", style="Title.TLabel").pack(anchor="w", padx=28, pady=13)

        body = ttk.Frame(self.root, padding=(22, 16, 22, 14))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)

        folder_card = ttk.Frame(body, style="Card.TFrame", padding=14)
        folder_card.grid(row=0, column=0, sticky="ew", pady=(0, 11))
        folder_card.columnconfigure(1, weight=1)
        ttk.Label(folder_card, text="文件夹", style="Section.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 14))
        self.folder_entry = ttk.Entry(folder_card, textvariable=self.folder, state="readonly")
        self.folder_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        ttk.Button(folder_card, text="选择文件夹", command=self._choose_folder).grid(row=0, column=2)
        ttk.Button(folder_card, text="重新读取", command=self._load_folder).grid(row=0, column=3, padx=(8, 0))
        ttk.Label(folder_card, text="支持从资源管理器拖入文件夹，只读取当前目录。", style="CardMuted.TLabel").grid(row=1, column=1, columnspan=3, sticky="w", pady=(7, 0))

        rule_card = ttk.Frame(body, style="Card.TFrame", padding=14)
        rule_card.grid(row=1, column=0, sticky="ew", pady=(0, 11))
        rule_card.columnconfigure(1, weight=1)
        ttk.Label(rule_card, text="改名规则", style="Section.TLabel").grid(row=0, column=0, sticky="nw", padx=(0, 15), pady=(3, 0))
        self.rule_combo = ttk.Combobox(rule_card, textvariable=self.rule, values=MODES, state="readonly", width=16)
        self.rule_combo.grid(row=0, column=1, sticky="w")

        self.find_frame = ttk.Frame(rule_card, style="Card.TFrame")
        ttk.Label(self.find_frame, text="查找", style="CardMuted.TLabel").grid(row=0, column=0, padx=(0, 6))
        ttk.Entry(self.find_frame, textvariable=self.find_text, width=20).grid(row=0, column=1, padx=(0, 13))
        ttk.Label(self.find_frame, text="替换为", style="CardMuted.TLabel").grid(row=0, column=2, padx=(0, 6))
        ttk.Entry(self.find_frame, textvariable=self.replace_text, width=20).grid(row=0, column=3)

        self.text_frame = ttk.Frame(rule_card, style="Card.TFrame")
        self.text_label = ttk.Label(self.text_frame, text="添加前缀", style="CardMuted.TLabel")
        self.text_label.grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(self.text_frame, textvariable=self.rule_text, width=34).grid(row=0, column=1)

        self.sequence_frame = ttk.Frame(rule_card, style="Card.TFrame")
        ttk.Label(self.sequence_frame, text="起始序号", style="CardMuted.TLabel").grid(row=0, column=0, padx=(0, 6))
        ttk.Entry(self.sequence_frame, textvariable=self.start_number, width=7).grid(row=0, column=1, padx=(0, 12))
        ttk.Label(self.sequence_frame, text="位数", style="CardMuted.TLabel").grid(row=0, column=2, padx=(0, 6))
        ttk.Entry(self.sequence_frame, textvariable=self.number_width, width=5).grid(row=0, column=3, padx=(0, 12))
        ttk.Label(self.sequence_frame, text="分隔符", style="CardMuted.TLabel").grid(row=0, column=4, padx=(0, 6))
        ttk.Entry(self.sequence_frame, textvariable=self.separator, width=5).grid(row=0, column=5, padx=(0, 12))
        ttk.Checkbutton(self.sequence_frame, text="保留原文件名", variable=self.keep_original, style="Card.TCheckbutton").grid(row=0, column=6)

        self.rule_hint = ttk.Label(rule_card, text="查找和替换只处理扩展名前的文件名部分。", style="CardMuted.TLabel")
        self.rule_hint.grid(row=2, column=1, sticky="w", pady=(9, 0))
        self.rule_combo.bind("<<ComboboxSelected>>", self._show_rule_controls)

        preview_card = ttk.Frame(body, style="Card.TFrame", padding=11)
        preview_card.grid(row=2, column=0, sticky="nsew", pady=(0, 11))
        preview_card.columnconfigure(0, weight=1)
        preview_card.rowconfigure(1, weight=1)
        top_line = ttk.Frame(preview_card, style="Card.TFrame")
        top_line.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        ttk.Label(top_line, text="改名预览", style="Section.TLabel").pack(side="left")
        ttk.Label(top_line, textvariable=self.summary, style="CardMuted.TLabel").pack(side="right")

        tree_frame = ttk.Frame(preview_card, style="Card.TFrame")
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(tree_frame, columns=("old", "new", "state"), show="headings", selectmode="browse")
        self.tree.heading("old", text="原文件名")
        self.tree.heading("new", text="新文件名预览")
        self.tree.heading("state", text="状态")
        self.tree.column("old", width=350, minwidth=120)
        self.tree.column("new", width=350, minwidth=120)
        self.tree.column("state", width=96, minwidth=96, stretch=False, anchor="center")
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("changed", foreground=self.INK)
        self.tree.tag_configure("same", foreground=self.MUTED)
        self.tree.tag_configure("problem", foreground=self.RED)

        bottom = ttk.Frame(body)
        bottom.grid(row=3, column=0, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.undo_button = ttk.Button(bottom, text="撤销上次改名", command=self._undo, state="disabled")
        self.undo_button.grid(row=0, column=1, padx=(8, 10))
        self.apply_button = ttk.Button(bottom, text="执行改名", style="Accent.TButton", command=self._apply, state="disabled")
        self.apply_button.grid(row=0, column=2)

    def _watch_inputs(self) -> None:
        for variable in (
            self.rule,
            self.find_text,
            self.replace_text,
            self.rule_text,
            self.start_number,
            self.number_width,
            self.separator,
            self.keep_original,
        ):
            variable.trace_add("write", self._schedule_preview)

    def _schedule_preview(self, *_args) -> None:
        self._cancel_preview()
        self.apply_button.state(["disabled"])
        self.preview_job = self.root.after(120, self._refresh_preview)

    def _cancel_preview(self) -> None:
        if self.preview_job is not None:
            self.root.after_cancel(self.preview_job)
            self.preview_job = None

    def _show_rule_controls(self, _event=None) -> None:
        self.find_frame.grid_remove()
        self.text_frame.grid_remove()
        self.sequence_frame.grid_remove()
        mode = self.rule.get()
        if mode == FIND_REPLACE:
            self.find_frame.grid(row=1, column=1, sticky="w", pady=(11, 0))
            self.rule_hint.configure(text="查找和替换只处理扩展名前的文件名部分。")
        elif mode in (PREFIX, SUFFIX):
            self.text_label.configure(text=mode)
            self.text_frame.grid(row=1, column=1, sticky="w", pady=(11, 0))
            self.rule_hint.configure(text="规则作用于文件名部分，扩展名保持不变。")
        else:
            self.sequence_frame.grid(row=1, column=1, sticky="w", pady=(11, 0))
            self.rule_hint.configure(text="按文件名排序编号，支持前置编号或仅编号。")
        self._schedule_preview()

    def _options(self) -> RenameOptions:
        mode = self.rule.get()
        if mode != NUMBER:
            return RenameOptions(mode, self.find_text.get(), self.replace_text.get(), self.rule_text.get())
        try:
            start = int(self.start_number.get())
            width = int(self.number_width.get())
        except ValueError:
            raise ValueError("请输入整数作为起始序号和位数。") from None
        if start < 0 or not 1 <= width <= 12:
            raise ValueError("起始序号至少为 0，位数需在 1 到 12 之间。")
        return RenameOptions(
            mode=mode,
            start=start,
            width=width,
            separator=self.separator.get(),
            keep_original=self.keep_original.get(),
        )

    def _choose_folder(self) -> None:
        if self.busy:
            return
        self.busy = True
        try:
            folder = filedialog.askdirectory(
                parent=self.root,
                initialdir=self.folder.get() or None,
                title="选择包含待改名文件的文件夹",
            )
        finally:
            self.busy = False
        if folder:
            self._drop_folder(Path(folder))

    def _drop_folder(self, folder: Path) -> None:
        if self.busy:
            return
        self.folder.set(str(folder))
        self._load_folder()

    def _read_selected_folder(self) -> str:
        self.contents = None
        if not self.folder.get():
            return "请选择或拖入一个文件夹。"
        try:
            self.contents = read_folder(Path(self.folder.get()))
        except OSError as error:
            messagebox.showerror("读取文件夹失败", str(error), parent=self.root)
            return "读取失败，请重新选择文件夹。"
        return f"已读取 {len(self.contents.files)} 个文件。"

    def _load_folder(self) -> None:
        self.status.set(self._read_selected_folder())
        self._refresh_preview()

    def _refresh_after_operation(self, message: str) -> None:
        self._read_selected_folder()
        self.status.set(message if self.contents is not None else "读取文件夹失败，请重新选择。")
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        self._cancel_preview()
        self.tree.delete(*self.tree.get_children())
        self.entries = []
        self.apply_button.state(["disabled"])
        if self.contents is None:
            self.summary.set("目录不可用" if self.folder.get() else "尚未选择文件夹")
            return
        if not self.contents.files:
            self.summary.set("文件夹中没有可改名的文件")
            return
        try:
            self.entries = build_preview(self.contents, self._options())
        except ValueError as error:
            self.summary.set(str(error))
            return

        ready_count = 0
        issue_count = 0
        for entry in self.entries:
            if entry.status == READY:
                ready_count += 1
                tag = "changed"
            elif entry.status == UNCHANGED:
                tag = "same"
            else:
                issue_count += 1
                tag = "problem"
            self.tree.insert(
                "", "end",
                values=(entry.source.path.name, entry.target_name or "（空）", entry.status),
                tags=(tag,),
            )
        self.summary.set(f"{len(self.entries)} 个文件 · {ready_count} 项待改名 · {issue_count} 项需处理")
        if ready_count and not issue_count:
            self.apply_button.state(["!disabled"])

    def _apply(self) -> None:
        if self.busy or self.apply_button.instate(["disabled"]):
            return
        entries = self.entries
        count = sum(entry.status == READY for entry in entries)
        self.busy = True
        try:
            confirmed = messagebox.askyesno(
                "确认改名", f"即将改名 {count} 个文件。是否继续？", parent=self.root
            )
            if not confirmed:
                return
            self.last_rename = apply_preview(entries)
        except (OSError, RenameTransactionError) as error:
            messagebox.showerror("改名失败", str(error), parent=self.root)
            self._load_folder()
        else:
            self.undo_button.state(["!disabled"])
            self._refresh_after_operation(f"已改名 {count} 个文件。")
        finally:
            self.busy = False

    def _undo(self) -> None:
        if self.busy or not self.last_rename:
            return
        self.busy = True
        try:
            undo_rename(self.last_rename)
        except (OSError, RenameTransactionError) as error:
            messagebox.showerror("撤销失败", str(error), parent=self.root)
            self._load_folder()
        else:
            count = len(self.last_rename)
            self.last_rename = None
            self.undo_button.state(["disabled"])
            self._refresh_after_operation(f"已还原 {count} 个文件的名称。")
        finally:
            self.busy = False

    def _close(self) -> None:
        self._cancel_preview()
        if self.drop_adapter is not None:
            self.drop_adapter.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    FileRenamerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
