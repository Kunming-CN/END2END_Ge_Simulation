# GeSignal — HPGe radiation-to-readout simulation

GeSignal follows gamma-ray energy deposits in high-purity germanium through charge induction and detector readout. Browse saved research or run and analyze your own simulation.

[Explore the website](https://kunming-cn.github.io/END2END_Ge_Simulation/) · [Choose a research study](https://kunming-cn.github.io/END2END_Ge_Simulation/results/index.html) · [Download and run locally](https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html)

## Run a simulation

[Download the student software](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/latest/download/END2END-Ge-Student.zip), extract it and open **`START_HERE.html`**. The included [installation guide](tools/site_guide.html#requirements) opens in your browser. The archive contains source, models and dependency locks.

| Computer | Install first | Then prepare the project |
|---|---|---|
| Windows x64 | Windows Python 3.10+ (3.13 recommended) with NumPy in that same Python; Juliaup; WSL2 with Ubuntu-24.04; Pixi inside Ubuntu | Follow the [Windows commands](https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#setup): install Julia 1.13.0 and the locked Julia packages, install the locked WSL transport packages, acquire the cryostat files and build the exporters. Launch `Control.cmd` with the configured Python. |
| macOS 13+ · Apple Silicon or Intel | Juliaup, Pixi 0.81+ and Apple Command Line Tools, using a native Terminal | Follow the [Mac commands](https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#setup-macos), then run `Setup.command`. It installs the locked Python/transport and Julia packages, fetches cryostat files and builds exporters. Open `Control.command` afterward. |

The [package tables](https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#languages) list the pinned Python, Julia and C++ dependencies. On Windows, Control uses Windows Python with NumPy and transport runs in WSL. Student runs require no Git, Node.js, GPU or ParaView.

After setup, follow the [first SAP22/Cs-137 run](https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html#local-control). Saved studies live on the website. GeGI calibration is a separate download.

## Explore saved results

- [Follow one signal](https://kunming-cn.github.io/END2END_Ge_Simulation/learn/signals/index.html) from a saved Cs-137 energy deposit to readout.
- [Browse the research](https://kunming-cn.github.io/END2END_Ge_Simulation/results/index.html): GeGI archived-library shared readout, four independent GeGI acquisitions, and separate Cs-137 10K and 1M studies. Each keeps its own sample, settings and identities.
- Inspect the [17 detector models](https://kunming-cn.github.io/END2END_Ge_Simulation/detectors/index.html) and their [cryostat assemblies](https://kunming-cn.github.io/END2END_Ge_Simulation/assemblies/index.html). Control lists executable combinations.

Geant4/remage provides radiation deposits; SolidStateDetectors.jl calculates fields, drift and electrode charge. LBNL examples use analog shaping and a peak ADC. GeGI studies use nominal digitized strip readout and signal-derived interaction candidates. [Methods and interpretation](https://kunming-cn.github.io/END2END_Ge_Simulation/methods/index.html) distinguish functional software checks, numerical convergence and agreement with experiment.

## Work with the source

`transport/` owns radiation deposits, `simulation/` owns fields, drift and analog electronics, and `tools/gegi_digital_readout.py` implements the GeGI digital branches. The maintained generators in `tools/` build the saved website in `docs/`. [Maintenance guide](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/main/tools/MAINTENANCE.md) · [Current handoff](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/main/PROGRESS.md)

[Issues](https://github.com/Kunming-CN/END2END_Ge_Simulation/issues) · [Contributing](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/main/CONTRIBUTING.md) · [Citation](CITATION.cff) · [MIT license](LICENSE) · [Third-party and data rights](THIRD_PARTY_NOTICES.md)
