"""NYC grid preprocessing for Figures 7–9 and 13–14."""
import numpy as np

from .design import TYPE_COUNTS

GRID = 20


def trip_counts(pickups, dropoffs):
    """Count trips after filtering each endpoint stream independently."""
    coords = np.stack([pickups, dropoffs], axis=1).astype(float)
    x, y = coords[:, :, 0], coords[:, :, 1]
    valid = (-75 < x) & (x < -73) & (40 < y) & (y < 42)
    # Increasing x in the published preprocessing points west.
    coords[:, :, 0] *= -1
    included = coords[valid]
    count = int(valid.sum(axis=0).min())
    if not count:
        raise ValueError("No valid pickup/drop-off coordinates")
    center = included.mean(axis=0)
    radius = 3 * included.std(axis=0, ddof=1)
    if (radius <= 0).any():
        raise ValueError("Cannot build a grid with zero extent")

    def cells(side):
        # Align the filtered streams by position up to their common length.
        points = coords[valid[:, side], side][:count]
        xy = np.floor((points - (center - radius)) / (2 * radius / GRID))
        col, row = xy.clip(0, GRID - 1).astype(int).T
        return GRID * col + row

    n = GRID ** 2
    return np.bincount(cells(0) * n + cells(1), minlength=n * n).reshape(n, n)


def top_types(counts, m):
    """Return normalized rates and (pickup x,y, drop-off x,y) in the same order."""
    indices = np.argsort(counts.ravel())[-m:]
    volumes = counts.ravel()[indices]
    if len(indices) != m or volumes.min() == 0:
        raise ValueError(f"Fewer than {m} occupied trip types")
    origin, destination = np.unravel_index(indices, counts.shape)
    mapping = np.column_stack((*divmod(origin, GRID), *divmod(destination, GRID)))
    return volumes / volumes.sum(), mapping


def weights(mapping, factor):
    """Cap the shortest pickup-first route at the total solo distance."""
    origin, destination = mapping[:, :2], mapping[:, 2:]

    def distance(x, y):
        return np.abs(x[:, None] - y[None, :]).sum(axis=2)

    direct = distance(origin, destination)
    single = direct.diagonal()
    middle = np.minimum(np.minimum(direct, direct.T), np.minimum.outer(single, single))
    shared = distance(origin, origin) + middle + distance(destination, destination)
    separate = np.add.outer(single, single)
    reward = np.maximum(factor * separate - shared, 0.0)
    # Factor A scales the reward only. Equal distance is admissible.
    reward[shared > separate] = 0.0
    if reward.max() <= 0:
        raise ValueError("No positive NYC weights")
    return reward / reward.max()


def prepare(path):
    """Map the raw trip coordinates to the most frequent origin-destination pairs."""
    with np.load(path, allow_pickle=False) as trips:
        counts = trip_counts(trips["pickups"], trips["dropoffs"])
    return {m: top_types(counts, m) for m in TYPE_COUNTS}
