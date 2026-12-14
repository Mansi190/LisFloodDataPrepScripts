"""Agreed CoreStack v3 mapping for the annual four-surface baseline."""
from pathlib import Path
import numpy as np

import glc_fcs_classes as glc

LULC_START_YEAR = 2003
CORESTACK_START_YEAR = 2017
STATIC_REFERENCE_YEAR = 2017
LULC_END_YEAR = 2024
LULC_YEARS = range(LULC_START_YEAR, LULC_END_YEAR + 1)


def annual_source(year):
    if year < CORESTACK_START_YEAR:
        return f'{glc.ASSET}:{glc.band(year)}'
    return get_lulc_asset(year)


def get_lulc_asset(year):
    return ('projects/corestack-datasets/assets/datasets/LULC_v3_river_basin/'
            f'pan_india_lulc_v3_{year}_{year + 1}')


MAPPING_VERSION = 'corestack-annual-v1'
CLASS_LABELS = {
    0: 'Background', 1: 'Built up', 2: 'Kharif water',
    3: 'Kharif and rabi water', 4: 'Kharif and rabi and zaid water',
    5: 'Crops', 6: 'Trees', 7: 'Barren land', 8: 'Single Kharif Cropping',
    9: 'Single Non-Kharif Cropping', 10: 'Double Cropping',
    11: 'Triple/Annual/Perennial Cropping', 12: 'Shrubs and Scrubs',
}
CROP_CLASSES = (5, 8, 9, 10, 11)
OTHER_CLASSES = tuple(sorted((*CROP_CLASSES, 7, 12)))
FRACTION_CLASSES = {
    'fracsealed': (1,), 'fracwater': (2, 3, 4),
    'fracforest': (6,), 'fracother': OTHER_CLASSES,
}
ZERO_FRACTIONS = ('fracirrigated', 'fracrice')
VALID_CLASSES = tuple(sorted(c for group in FRACTION_CLASSES.values() for c in group))
CLASS_FRACTIONS = tuple(f'fracother_class{c}' for c in OTHER_CLASSES)
EXPORT_BANDS = ('lulc', *FRACTION_CLASSES, *CLASS_FRACTIONS, 'fracvalid')


ANNUAL_FRACTIONS = (*FRACTION_CLASSES, *ZERO_FRACTIONS)


def provenance(year=STATIC_REFERENCE_YEAR):
    return dict(mapping_version=MAPPING_VERSION, asset=get_lulc_asset(year), source_year=f"{year}-{year + 1}",
                class_labels=CLASS_LABELS, fractions=FRACTION_CLASSES,
                zero_fractions=ZERO_FRACTIONS,
                coverage_policy="recognized-area-v1",
                assumptions=['Classes 2–4 represent water all year.',
                             'Class 6 tree cover is a forest proxy.',
                             'Built-up class 1 is a sealed-surface proxy.',
                             'Irrigation and paddy processes are not separately represented.',
                             'Fractions describe recognized source area; missing area is assumed to have the same composition.'])


def validate_fractions(values, domain, require_classes=False, require_zero=False):
    """Reject missing coverage and inconsistent partitions; never normalize silently."""
    domain = np.asarray(domain, dtype=bool)
    names = list(FRACTION_CLASSES)
    if require_classes:
        names += list(CLASS_FRACTIONS)
    if require_zero:
        names += list(ZERO_FRACTIONS)
    for name in names:
        arr = np.asarray(values[name])
        if arr.shape != domain.shape:
            raise ValueError(f'{name}: grid shape mismatch')
        if not np.all(np.isfinite(arr[domain]) & (arr[domain] >= 0) & (arr[domain] <= 1)):
            raise ValueError(f'{name}: invalid or missing fraction inside domain')
    if not np.allclose(sum(values[n] for n in FRACTION_CLASSES)[domain], 1, atol=1e-4, rtol=0):
        raise ValueError('Surface fractions must sum to one; check background/unknown coverage')
    if require_classes and not np.allclose(
            sum(values[n] for n in CLASS_FRACTIONS)[domain], values['fracother'][domain], atol=1e-4, rtol=0):
        raise ValueError('Other class fractions must sum to fracother')
    for name in ZERO_FRACTIONS:
        if name in values and np.any(values[name][domain] != 0):
            raise ValueError(f'{name} must be zero for the agreed baseline')


def validate_annual_maps(directory, x, y, active, reference):
    """Check cropped time stacks against the calibration grid and static maps."""
    from contextlib import ExitStack
    import json
    import netCDF4

    with ExitStack() as stack:
        maps = {}
        for name in ANNUAL_FRACTIONS:
            ds = stack.enter_context(netCDF4.Dataset(Path(directory) / f'{name}_annual.nc'))
            if json.loads(getattr(ds, 'source_assets', '[]')) != [annual_source(y) for y in LULC_YEARS]:
                raise ValueError(f'{name}: annual LULC sources do not match configured years')
            t = ds['time']
            dates = netCDF4.num2date(t[:], t.units, calendar=t.calendar)
            if ([d.isoformat() for d in dates] != [f'{year}-01-01T00:00:00' for year in LULC_YEARS]
                    or ds[name].dimensions != ('time', 'y', 'x')
                    or not np.array_equal(ds['x'][:], x) or not np.array_equal(ds['y'][:], y)):
                raise ValueError(f'{name}: annual dates or calibration grid mismatch')
            maps[name] = ds[name]
        for i, year in enumerate(LULC_YEARS):
            values = {n: np.ma.filled(v[i], np.nan) for n, v in maps.items()}
            validate_fractions(values, active, require_zero=True)
            if year == STATIC_REFERENCE_YEAR:
                for name in FRACTION_CLASSES:
                    if not np.allclose(reference[name][active], values[name][active]):
                        raise ValueError(f'{name}: static fractions differ from {year}')


def read_fractions(directory, grid, domain, require_classes=False):
    import rasterio
    names = (*FRACTION_CLASSES, *ZERO_FRACTIONS, *(CLASS_FRACTIONS if require_classes else ()))
    values = {}
    for name in names:
        with rasterio.open(Path(directory) / f'{name}.tif') as src:
            if (src.crs != grid['crs'] or src.transform != grid['transform'] or
                    src.shape != domain.shape):
                raise ValueError(f'{name}: grid does not match area.tif')
            if src.tags().get('source_asset') != get_lulc_asset(STATIC_REFERENCE_YEAR):
                raise ValueError(f'{name}: regenerate LULC for the {STATIC_REFERENCE_YEAR} reference year')
            values[name] = src.read(1, masked=True).astype('float64').filled(np.nan)
    validate_fractions(values, domain, require_classes, require_zero=True)
    return values


def lai_sample_mask(fraction, domain, threshold):
    """Prefer pure cells; fallback uses only cells containing this surface."""
    eligible = domain & np.isfinite(fraction) & (fraction > 0)
    selected = eligible & (fraction >= threshold)
    if not selected.any() and eligible.any():
        selected = eligible & (fraction >= np.percentile(fraction[eligible], 95))
    return selected
