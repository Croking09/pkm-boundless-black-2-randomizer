"""Tkinter entry point."""

import tkinter as tk

from boundless_randomizer.app import service

from .window import RandomizerWindow


def gui() -> None:
    root = tk.Tk()
    RandomizerWindow(root, service.save).pack(fill="both", expand=True)
    root.mainloop()
