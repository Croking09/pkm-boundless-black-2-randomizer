"""Main window and user actions for the randomizer."""

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from secrets import randbits
from tkinter import filedialog, messagebox, ttk

from boundless_randomizer.core.config import VERSION
from boundless_randomizer.infrastructure.presets import load_preset, save_preset

from .options_panel import OptionsPanel

ROM_FILE_TYPES = [("Nintendo DS ROM", "*.nds")]
PRESET_FILE_TYPES = [("Boundless preset", "*.json")]
SaveRom = Callable[[str, str, str, set[str], bool, int], list[str]]


class RandomizerWindow(ttk.Frame):
    def __init__(self, root: tk.Tk, save_rom: SaveRom) -> None:
        super().__init__(root, padding=18)
        self._parent_window = root
        self._save_rom = save_rom
        self._source = tk.StringVar(master=self)
        self._seed = tk.StringVar(master=self)
        self._full_log = tk.BooleanVar(master=self, value=True)
        self._status = tk.StringVar(
            master=self, value="Select an original or translated, unrandomized ROM."
        )

        root.title(f"Boundless Randomizer {VERSION}")
        root.geometry("1200x790")
        root.minsize(1000, 690)
        self._build_layout()

    def _build_layout(self) -> None:
        ttk.Label(
            self,
            text=f"Boundless Randomizer v{VERSION}",
            font=("Segoe UI", 22, "bold"),
        ).pack(anchor="w")
        ttk.Label(self, text="Boundless Black 2 v1.0.6 / v1.0.8").pack(
            anchor="w", pady=(0, 12)
        )

        source_row = ttk.Frame(self)
        source_row.pack(fill="x")
        ttk.Entry(source_row, textvariable=self._source).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(source_row, text="Select ROM", command=self._browse).pack(
            side="right"
        )

        self._options_panel = OptionsPanel(self)
        self._options_panel.pack(fill="x", pady=10)

        seed_row = ttk.Frame(self)
        seed_row.pack(fill="x")
        ttk.Label(seed_row, text="Seed").pack(side="left", padx=(0, 6))
        ttk.Entry(seed_row, textvariable=self._seed).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(seed_row, text="Random seed", command=self._new_seed).pack(
            side="right"
        )
        ttk.Checkbutton(
            self, text="Write a full log with spoilers", variable=self._full_log
        ).pack(anchor="w", pady=(5, 0))
        ttk.Label(self, textvariable=self._status, wraplength=740).pack(
            anchor="w", pady=8
        )

        actions = ttk.Frame(self)
        actions.pack(fill="x")
        ttk.Button(actions, text="Import preset", command=self._import_preset).pack(
            side="left"
        )
        ttk.Button(actions, text="Export preset", command=self._export_preset).pack(
            side="left"
        )
        ttk.Button(actions, text="Generate ROM", command=self._generate).pack(
            side="right"
        )

    def _browse(self) -> None:
        source = filedialog.askopenfilename(
            parent=self._parent_window, filetypes=ROM_FILE_TYPES
        )
        if source:
            self._source.set(source)

    def _new_seed(self) -> None:
        self._seed.set(str(randbits(64)))

    def _generate(self) -> None:
        source = self._source.get()
        if not Path(source).is_file():
            self._show_error("Select a ROM file.")
            return

        if not self._seed.get().strip():
            self._new_seed()
        output = filedialog.asksaveasfilename(
            parent=self._parent_window,
            initialfile="Boundless_Randomized.nds",
            defaultextension=".nds",
            filetypes=ROM_FILE_TYPES,
        )
        if not output:
            return

        full_log = self._full_log.get()
        self._status.set("Generating and verifying the ROM…")
        self._parent_window.configure(cursor="watch")
        try:
            self._parent_window.update_idletasks()
            self._save_rom(
                source,
                output,
                self._seed.get().strip(),
                self._options_panel.selection(),
                full_log,
                self._options_panel.stab_percent(),
            )
        except Exception as error:
            self._status.set("ROM generation failed.")
            self._show_error(str(error))
            return
        finally:
            self._parent_window.configure(cursor="")

        self._status.set("ROM and verification report saved.")
        reports = ".verificacion.txt and .log.txt" if full_log else ".verificacion.txt"
        messagebox.showinfo(
            "Generation complete",
            f"ROM saved. See {reports} next to the output file.",
            parent=self._parent_window,
        )

    def _import_preset(self) -> None:
        path = filedialog.askopenfilename(
            parent=self._parent_window, filetypes=PRESET_FILE_TYPES
        )
        if not path:
            return

        try:
            options, seed, stab_percent = load_preset(path)
        except (OSError, ValueError) as error:
            self._show_error(str(error))
            return

        self._options_panel.apply_selection(options)
        self._options_panel.apply_stab_percent(stab_percent)
        if seed and messagebox.askyesno(
            "Import seed",
            "Import the seed from this preset?",
            parent=self._parent_window,
        ):
            self._seed.set(seed)
        self._status.set("Preset imported.")

    def _export_preset(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self._parent_window,
            initialfile="Boundless_preset.json",
            defaultextension=".json",
            filetypes=PRESET_FILE_TYPES,
        )
        if not path:
            return

        try:
            save_preset(
                path,
                self._options_panel.selection(),
                self._seed.get().strip(),
                self._options_panel.stab_percent(),
            )
        except (OSError, ValueError) as error:
            self._show_error(str(error))
            return
        self._status.set("Preset saved.")

    def _show_error(self, message: str) -> None:
        messagebox.showerror("Error", message, parent=self._parent_window)
