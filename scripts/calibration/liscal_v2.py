"""LisCal 2 interfaces shared by single-gauge preparation and validation."""
from importlib.metadata import distribution
from pathlib import Path
import sysconfig


def installed_script(name):
    package = distribution('liscal')
    if package.version != '2.0.0':
        raise RuntimeError(f'Expected liscal 2.0.0, found {package.version}')
    script = Path(sysconfig.get_path('scripts')) / name
    if not script.is_file() or not any(
        f.name == name and f.locate().resolve() == script.resolve()
        for f in package.files or ()
    ):
        raise RuntimeError(f'Cannot find installed LisCal script {script}')
    return script


def write_settings(cfg, sub, run_id, run_end, parameters):
    """Render a standalone preview without invoking the optimizer or simulator."""
    from liscal.templates import LisfloodSettingsTemplate

    # CAL_6 normally records this table while filtering model parameters.
    cfg.original_param_ranges = cfg.param_ranges.copy()
    return LisfloodSettingsTemplate(cfg, sub).write_template(
        run_id, cfg.prerun_start.strftime('%d/%m/%Y %H:%M'),
        cfg.prerun_end.strftime('%d/%m/%Y %H:%M'),
        '01/01/2003 00:00', run_end, cfg=cfg,
        out_dir=str(Path(sub.path) / 'out' / run_id),
        path_station=str(Path(cfg.subcatchment_path) / str(sub.obsid) / 'station'),
        parameters=parameters,
    )
