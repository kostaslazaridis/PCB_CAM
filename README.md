# PCB CAM

A browser tool that turns KiCad Gerber and Excellon drill files into G-code for milling printed circuit boards on a desktop CNC. It does the same job as FlatCAM, with nothing to install: open the page, drop in your files and download the G-code.

**Live version:** `https://<your-username>.github.io/pcb-cam/`

## What it does

- **Isolation routing** around the copper with a V-bit or a flat end mill, with as many edge passes as you want.
- **Several cutters on one board.** Large end mills clear the wide areas first and the smallest cutter (usually a V-bit) finishes the copper edges. You can clear a band around the copper or all copper that is not part of the circuit.
  - *Perfect* leaves no copper anywhere it clears.
  - *Fast* leaves small, isolated islands the big cutters can't reach, which saves time and does no harm.
- **Autoleveling.** The cutter is used as a conductive probe (`G38.2`) to measure a height map of the board. Every cut then follows the real surface. On LinuxCNC it runs inside one file. On GRBL and Marlin you run a probe file, then paste the controller output back into the page.
- **Drilling** with simple, dwell, peck or chip-breaking cycles, optionally as canned cycles (`G81`–`G83`, `G73`) on LinuxCNC. You can add the drill point length.
- **Drill mapping.** Each hole size is matched to the drill bits you own. When there is no exact bit, the page tells you and lets you pick a bit, the end mill, or skip those holes.
- **Helical milling** for holes bigger than your drills, and a continuous ramp (helix) for the board cutout, with optional tabs.
- **Stock.** Set the size of your copper-clad blank, drag the board to where it sits on it, and zero on the stock corner if you like. You get an error if the board does not fit.
- **Simulate tab.** A 3D preview of every file: the cutter moves along the path, material is removed as it cuts, and you can see the tabs and the through-cuts. It has play, scrub and step controls and highlights the G-code line being run.
- **Board 3D tab.** The finished board from its Gerbers, with copper, solder mask, pad finish, silkscreen and plated or non-plated holes. Every layer can be switched off, and there is an "as milled" view.

## Supported machines

| Machine | Output |
|---|---|
| Pocket NC V2-10 / V2-50 | LinuxCNC `.ngc`, tool changes, optional `G0 A0 B0` |
| Other LinuxCNC machines | `.ngc` with `T… M6` / `G43` |
| GRBL (3018 and similar, Candle / UGS / bCNC) | `.nc`, one tool per file, no canned cycles |
| Marlin | `.gcode`, `;` comments, explicit rapid feed, no `M30` |

## Quick start

1. In KiCad, plot Gerbers (`F.Cu`, `Edge.Cuts`, and optionally `B.Cu`, mask and silkscreen) and generate the drill file(s).
2. Open the page and drop all the files onto it. Each file's role (copper, outline, drill…) is detected automatically and can be changed.
3. Choose your machine, cutters, depths and feeds. The preview shows the paths, and anything red needs your attention.
4. Check the result in **Simulate**, then save the numbered files and run them in order.

## Autoleveling wiring

Connect the controller's probe input to the board copper with a crocodile clip, and the probe ground to the cutter through the spindle body. The spindle must be off while probing. Before running anything, touch the clip to the cutter and check that the controller shows the probe triggered.

On the Pocket NC the probe input is shared with its tool-length probe. Check with Penta before wiring a clip to it.

## Hosting it yourself

The whole app is one self-contained `index.html`. To host it with GitHub Pages:

1. Put `index.html` in the root of a public repository.
2. Go to **Settings → Pages** and select the `main` branch, folder `/ (root)`.

It also works offline: just open the file in a browser.

## Important

This tool has **not been tested on a real machine** yet. Always check the G-code in a simulator, or run it in the air with Z raised, before cutting. Start with conservative feeds and depths, keep a hand near the emergency stop, and wear a mask: FR4 dust contains glass fibre.
