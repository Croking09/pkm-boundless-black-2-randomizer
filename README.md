# Boundless Black 2 Randomizer 1.0

A graphical randomizer for Pokémon Boundless Black 2 v1.0.6 and v1.0.8. It uses independent rolls and similar base stat totals (BST) to create a randomlocke with a difficulty curve close to the source ROM.

## Getting started

You need Python 3.10 or later with Tkinter and a local, unrandomized Boundless Black 2 ROM. From the repository directory, open the application:

```powershell
python -m boundless_randomizer
```

1. Click **Select ROM** and choose your source `.nds` file.
2. Select the features you want to randomize. The default selection randomizes wild encounters. **All options (experimental)** selects the full randomlocke configuration.
3. Enter a seed, click **Random seed**, or leave the field blank to generate one automatically.
4. Click **Generate ROM** and choose a new output filename. The application reads your source ROM and applies the changes to a copy.
5. Open the generated `.nds` file in your emulator.

## Randomization options

| Feature | What it changes |
| --- | --- |
| Starters | Chooses the first stage of a three-stage evolution line. Each starter has exactly three moves when received, including at least one damaging move. |
| Wild encounters | Rolls each encounter slot independently within its zone, preserving encounter levels and favouring replacements with a similar BST. |
| Gifts, statics, and events | Randomizes supported encounter groups using the same BST rule. References that belong to the same scripted encounter share a replacement. |
| Catch 'Em All | Prioritizes eligible species that have not yet been placed across the enabled wild, gift, static, and event groups. Enable at least one of those groups. The detailed log reports the number of distinct species placed. |
| Ground and hidden items | Draws a replacement for each eligible pickup slot. Item quantities across the game can change. |
| Secondary shops | Changes eligible stock, filters out mail, unusable items, and main shop stock from replacement candidates, and balances prices for items introduced into the stock. |
| Level-up moves | Keeps the original level slots and orders randomized replacements by increasing power. Evolution moves and matching evolution requirements are preserved. The starter moves follow the separate rule above. |
| Abilities | Draws abilities per Pokémon. Wonder Guard is removed even when this option is disabled. |
| TMs and compatibility | Randomizes TM moves and TM compatibility independently. HM moves and compatibility are preserved. |
| Trainers | Replaces team members with Pokémon of similar BST. Mega slots receive another Mega-capable Pokémon and its matching Mega Stone. Other held items are removed. |

Use the four **Eligible Pokémon** checkboxes to include Legendary Pokémon, Mythical Pokémon, Ultra Beasts, or Paradox Pokémon independently. They are off by default. These settings apply to wild encounters, gifts, statics, events, trainers, and Catch 'Em All. Encounter-specific restrictions still apply. The starter pool stays unchanged. **All options (experimental)** selects the randomization features and retains your category choices. If a candidate pool has no close BST match, the randomizer uses the closest eligible alternatives. Scripted encounters outside the verified groups retain their original data.

### Level-up move STAB

With **Random progressive level-up moves** selected, use **Level-up move STAB (%)** to set the target share of randomized slots filled with damaging moves matching one of the Pokémon's types. The default is 50%. The target is rounded to a whole number of moves and adjusted if there are too few distinct candidates. Preserved moves and the three starting moves use their own rules.

## Seeds, presets, and reports

- For the same generated ROM, use the same randomizer version, source ROM, seed, options, and STAB percentage when level-up move randomization is enabled.
- **Export preset** saves the selected options, seed, and STAB percentage to a JSON file. **Import preset** restores the options and percentage and lets you choose whether to import the seed.
- The output has a companion `.verificacion.txt` report with ROM hashes and a configuration fingerprint. Keep **Write a full log with spoilers** enabled to also get a `.log.txt` listing the changes and the seed used.

## Project structure

| Location | Responsibility |
| --- | --- |
| `presentation/` | Tkinter window, form controls, and file dialogs. |
| `core/` | Option validation, workflow, and randomization rules. |
| `infrastructure/` | ROM formats, Boundless archive profiles, patches, presets, and reports. |

`app.py` connects the service to the ROM repository and report writer. The repository plans the changes, writes them to the new ROM, and verifies the applied bytes.
