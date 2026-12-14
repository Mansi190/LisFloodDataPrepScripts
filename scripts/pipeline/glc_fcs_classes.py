"""GLC_FCS30D annual tiles, https://gee-community-catalog.org/projects/glc_fcs/."""

ASSET = 'projects/sat-io/open-datasets/GLC-FCS30D/annual'
MAPPING_VERSION = 'glc-fcs30d-v1'
LAST_YEAR = 2022
FRACTION_CLASSES = {
    'fracsealed': (190,),
    'fracwater': (210,),
    'fracforest': (51, 52, 61, 62, 71, 72, 81, 82, 91, 92, 185),
    # Crops (including irrigated crops), shrubs, grasses, non-mangrove wetlands and bare land.
    'fracother': (10, 11, 12, 20, 120, 121, 122, 130, 140, 150, 152, 153,
                  181, 182, 183, 184, 186, 187, 200, 201, 202),
}
VALID_CLASSES = tuple(sorted(c for group in FRACTION_CLASSES.values() for c in group))
FILL_CLASSES = (0, 250)
EXPORT_BANDS = (*FRACTION_CLASSES, 'fracvalid', 'ice', 'unknown')


def band(year):
    if not 2000 <= year <= LAST_YEAR:
        raise ValueError(f'No annual GLC_FCS30D band for {year}')
    return f'b{year - 1999}'


def labels(ee, region, year):
    tiles = ee.ImageCollection(ASSET).filterBounds(region).select([band(year)])
    # Mosaic has no reliable default resolution. Aggregate on the native pixel grid.
    def mask_fill(image):
        return image.updateMask(image.neq(0).And(image.neq(250)))

    return tiles.map(mask_fill).mosaic().setDefaultProjection(tiles.first().projection())


def provenance(year):
    return dict(mapping_version=MAPPING_VERSION, asset=ASSET, band=band(year),
                source_year=str(year), fractions=FRACTION_CLASSES, excluded=FILL_CLASSES,
                review_required=[220], zero_fractions=['fracirrigated', 'fracrice'],
                coverage_policy='recognized-area-v1')
