"""Controls for selecting which features to randomize."""

import tkinter as tk
from collections.abc import Collection
from tkinter import ttk

from boundless_randomizer.core.config import CODE_PATCH_OPTIONS, DEFAULT, OPTIONS


class OptionsPanel(ttk.LabelFrame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, text="Options", padding=10)
        self._option_vars: dict[str, tk.BooleanVar] = {}
        for index, (key, label) in enumerate(OPTIONS.items()):
            if key in CODE_PATCH_OPTIONS and "experimental" not in label:
                label += " (experimental)"
            checked = tk.BooleanVar(master=self, value=key in DEFAULT)
            self._option_vars[key] = checked
            ttk.Checkbutton(self, text=label, variable=checked).grid(
                row=index % 13, column=index // 13, sticky="w", pady=3, padx=(0, 16)
            )

        shortcuts = ttk.Frame(self)
        shortcuts.grid(row=13, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(shortcuts, text="Clear all", command=self._clear).pack(side="left")
        ttk.Button(shortcuts, text="Wild only", command=self._restore_defaults).pack(
            side="left"
        )
        ttk.Button(
            shortcuts, text="All options (experimental)", command=self._select_all
        ).pack(side="left")

    def selection(self) -> set[str]:
        return {key for key, checked in self._option_vars.items() if checked.get()}

    def apply_selection(self, options: Collection[str]) -> None:
        for key, checked in self._option_vars.items():
            checked.set(key in options)

    def _clear(self) -> None:
        self.apply_selection(set())

    def _restore_defaults(self) -> None:
        self.apply_selection(DEFAULT)

    def _select_all(self) -> None:
        self.apply_selection(self._option_vars)
