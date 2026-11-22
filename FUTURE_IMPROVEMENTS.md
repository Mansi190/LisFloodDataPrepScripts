# Future improvements

## Review which input maps need an area beyond the ROI

Later, check which input maps must be calculated over the full upstream
contributing region, including connected areas outside the ROI, before clipping
the results to the model domain.

In particular, review flow accumulation/upstream area and the channel properties
that depend on it, such as channel width, bankfull depth and the proposed
area-based ChanMan calculation. Distinguish maps that require the complete
upstream catchment from maps that need only a small processing buffer or local
values inside the ROI.

Do not assume that every neighbouring cell contributes: use drainage connectivity
to determine the required extent. This is a future review item, not a confirmed
problem with the current ROI. Boundary discharge forcing is a separate question
from the spatial extent needed to calculate these maps.
