# Boundless Black 2 Randomizer

A graphical randomizer for Boundless Black 2 v1.0.6. It requires Python 3.10 or later with Tkinter.

## Open the interface

From the repository folder, run:

```powershell
python -m boundless_randomizer
```

Select a source ROM, choose the randomization options, enter or generate a seed, and choose a new path for the output ROM. The default configuration randomizes wild encounters. The app writes a verification report alongside the output. Clear the full-log checkbox to hide spoilers. You can import and export settings as JSON presets.

## Architecture

| Location          | Responsibility                                                             |
| ----------------- | -------------------------------------------------------------------------- |
| `presentation/`   | Tkinter window, form controls, and file dialogs.                           |
| `core/`           | Option validation, workflow, and rules operating on game data.             |
| `infrastructure/` | Binary formats, Boundless ROM data, feature patches, presets, and reports. |

`app.py` connects the service to its Boundless ROM repository and report writer. The repository plans changes before writing a copy of the ROM. Within the same randomizer version, the same source ROM, seed, and options produce the same output ROM.
