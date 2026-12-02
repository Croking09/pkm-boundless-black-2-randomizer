"""Controls for selecting which features to randomize."""

import tkinter as tk
from collections.abc import Collection
from tkinter import ttk

from boundless_randomizer.core.config import (
    CODE_PATCH_OPTIONS,
    DEFAULT,
    DEFAULT_STAB_PERCENT,
    FEATURE_OPTIONS,
    SPECIES_OPTIONS,
    validate_stab_percent,
)


class OptionsPanel(ttk.LabelFrame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, text="Options", padding=10)
        self._option_vars: dict[str, tk.BooleanVar] = {}
        rows = (len(FEATURE_OPTIONS) + 2) // 3
        for index, (key, label) in enumerate(FEATURE_OPTIONS.items()):
            if key in CODE_PATCH_OPTIONS and "experimental" not in label:
                label += " (experimental)"
            checked = tk.BooleanVar(master=self, value=key in DEFAULT)
            self._option_vars[key] = checked
            ttk.Checkbutton(self, text=label, variable=checked).grid(
                row=index % rows, column=index // rows, sticky="w", pady=3, padx=(0, 16)
            )

        categories = ttk.LabelFrame(self, text="Eligible Pokémon", padding=8)
        categories.grid(row=rows, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        for index, (key, label) in enumerate(SPECIES_OPTIONS.items()):
            checked = tk.BooleanVar(master=self, value=False)
            self._option_vars[key] = checked
            ttk.Checkbutton(categories, text=label, variable=checked).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 16)
            )

        settings = ttk.Frame(self)
        settings.grid(row=rows + 1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(settings, text="Level-up move STAB (%)").pack(side="left")
        self._stab = tk.StringVar(master=self, value=str(DEFAULT_STAB_PERCENT))
        ttk.Spinbox(settings, from_=0, to=100, width=5, textvariable=self._stab).pack(
            side="left", padx=(8, 0)
        )
        shortcuts = ttk.Frame(self)
        shortcuts.grid(row=rows + 2, column=0, columnspan=3, sticky="w", pady=(8, 0))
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

    def stab_percent(self) -> int:
        try:
            return validate_stab_percent(int(self._stab.get()))
        except ValueError as error:
            raise ValueError("STAB must be an integer from 0 to 100.") from error

    def apply_stab_percent(self, value: int) -> None:
        self._stab.set(str(validate_stab_percent(value)))

    def _clear(self) -> None:
        self.apply_selection(set())

    def _restore_defaults(self) -> None:
        self.apply_selection(DEFAULT)

    def _select_all(self) -> None:
        self.apply_selection(
            FEATURE_OPTIONS.keys() | (self.selection() & SPECIES_OPTIONS.keys())
        )
