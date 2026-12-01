# AGENTS.md

## Scope

- The active project is the `boundless_randomizer/` Python package for Boundless Black 2 v1.0.6. Launch the Tkinter application with `python -m boundless_randomizer`.
- Use the current package as the source of truth for development. Keep the module launcher as the single application entry point.
- Preserve existing workspace changes and keep edits focused on the task.
- Support Python 3.10 and use the standard library by default. Ask before adding runtime dependencies or making a development tool mandatory.

## Workflow

- The user handles all Git and repository operations, including status queries, branches, commits, remotes, and pull requests. Agents edit workspace files and run local checks.

## Code and writing style

- Follow PEP 8 for new Python code. Use descriptive names and annotate parameters and return values in public interfaces.
- Write identifiers, comments, docstrings, documentation, and user-facing messages in English.
- Use Microsoft's Black Formatter extension (`ms-python.black-formatter`) for Python formatting in VS Code. Keep reformatting scoped to the task.

## Architecture

- `presentation/` handles the Tkinter interface and user-facing messages. It uses the workflow in `core/service.py`.
- `core/` validates options and contains game rules that operate on Python data. Keep Tkinter, binary formats, and ROM offsets out of the core.
- `infrastructure/` reads and writes the ROM. Reuse existing readers and validators. Look in `nds.py` for NDS/NARC primitives, `profile.py` for Boundless data and signatures, and `features/` for feature adapters.
- `app.py` connects the service to its adapters. Some event and TM rules still live in those adapters. Extract them when it helps the task at hand.

## Compatibility and ROM writes

- Preserve existing JSON preset semantics. `options=None` selects the defaults. An empty collection disables all options. Validate option dependencies in the core.
- The same randomizer version, source ROM, seed, and options must produce a byte-identical ROM. Derive a random number generator per feature and stabilize candidate ordering when data comes from unordered collections. Results may change between versions.
- Before planning binary writes, validate the expected signatures or values, record boundaries, and available space. Document the source file, table, or ROM version for new offsets. Stop with a clear error if the layout differs from what is expected.
- Open the source ROM read-only. Write to a new path and verify the applied bytes. On failure, clean up only files created by the current run. When full logging is disabled in the interface, omit the detailed log and information that would reveal the randomized contents.
- Keep ROMs and generated verification files out of the repository. Use local ROMs and temporary directories for checks that create files.

## Verification

- Check that the code compiles and runs without errors. Automated tests and functional checks are outside the default verification scope.
