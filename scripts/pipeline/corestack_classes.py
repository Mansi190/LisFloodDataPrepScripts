"""Agreed CoreStack v3 mapping for the static, four-surface baseline."""
from pathlib import Path
import numpy as np

ASSET = 'projects/corestack-datasets/assets/datasets/LULC_v3_river_basin/pan_india_lulc_v3_2024_2025'
SOURCE_YEAR = '2024-2025'
MAPPING_VERSION = 'corestack-static-v1'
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


def provenance():
    return dict(mapping_version=MAPPING_VERSION, asset=ASSET, source_year=SOURCE_YEAR,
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


def read_fractions(directory, grid, domain, require_classes=False):
    import rasterio
    names = (*FRACTION_CLASSES, *ZERO_FRACTIONS, *(CLASS_FRACTIONS if require_classes else ()))
    values = {}
    for name in names:
        with rasterio.open(Path(directory) / f'{name}.tif') as src:
            if (src.crs != grid['crs'] or src.transform != grid['transform'] or
                    src.shape != domain.shape):
                raise ValueError(f'{name}: grid does not match area.tif')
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
