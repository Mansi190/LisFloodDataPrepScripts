# LISFLOOD input preparation and calibration

This repository stores code, templates, and small configuration files. Scientific
datasets, downloaded inputs, calibration runs, and generated display products are
kept locally and excluded from Git. Start with
[the regeneration guide](docs/REGENERATE.md) to run on another machine.

```sh
git clone --depth 1 https://github.com/Mansi190/LisFloodDataPrepScripts.git
cd LisFloodDataPrepScripts
```

Use `--depth 1`: historical commits contain large generated datasets. Removing
them from the current tree does not remove those old Git objects. A full clone
still downloads that history. No history rewrite is required for this workflow.

- [Regenerate inputs and run the fresh single-gauge calibration](docs/REGENERATE.md)
- [Pipeline documentation](scripts/README.md)
- [Legacy multi-station calibration workspaces](Calibration/README.md)
- [Display scripts](display/README.md)

The current fresh profile targets **hybas_4120998630**, fits 2006–2015 after a
2003–2005 warm-up, and holds out 2016–2020. Its reference is **GRRR modeled
discharge, not measured gauge discharge**. Regeneration uses remote sources and
requires an Earth Engine account/project with access to the configured assets.
