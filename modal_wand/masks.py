"""One byte per pixel, in row-major order. NumPy is an optional accelerator."""
from collections import deque

try:
    import numpy as np
except ImportError:
    np = None


def distances(source, width, height, seed):
    if source.colorDepth() != "U8" or source.colorModel() != "RGBA":
        raise ValueError("Use an 8-bit RGB document or layer.")
    pixels = bytes(source.pixelData(0, 0, width, height))
    if len(pixels) != width * height * 4:
        raise ValueError("Could not read the selected source.")
    if np is not None:
        a = np.frombuffer(pixels, dtype=np.uint8).reshape(-1, 4).astype(np.int16)
        return np.abs(a - a[seed]).max(axis=1).astype(np.uint8).tobytes()
    channels = []
    for i in range(4):
        value = pixels[4 * seed + i]
        table = bytes(abs(v - value) for v in range(256))
        channels.append(pixels[i::4].translate(table))
    return bytes(map(max, *channels))


def contiguous(dist, width, seed):
    """Lowest threshold at which each pixel connects to the seed, 4-neighbor."""
    queues = [deque() for _ in range(256)]
    queues[0].append(seed)
    result = bytearray(len(dist))
    seen = bytearray(len(dist))
    seen[seed] = 1
    for level, queue in enumerate(queues):
        while queue:
            i = queue.popleft()
            x = i % width
            for j in (i-width, i+width, i-1 if x else -1, i+1 if x+1 < width else -1):
                if 0 <= j < len(dist) and not seen[j]:
                    seen[j] = 1
                    cost = max(level, dist[j])
                    result[j] = cost
                    queues[cost].append(j)
    return bytes(result)


def build(dist, existing, mode, radius, sharpness):
    gamma = 2 ** ((50-sharpness) / 10)
    radius = max(1, radius)
    table = bytes(int(255 * max(0, 1-i/radius)**gamma) for i in range(256))
    mask = dist.translate(table)
    if mode == "replace":
        return mask
    if existing is None:
        return mask if mode == "add" else bytes(len(mask))
    if np is not None:
        a = np.frombuffer(existing, dtype=np.uint8)
        b = np.frombuffer(mask, dtype=np.uint8)
        if mode == "add":
            return np.maximum(a, b).tobytes()
        return (a - np.minimum(a, b)).tobytes()
    if mode == "add":
        return bytes(map(max, existing, mask))
    return bytes(max(0, a-b) for a, b in zip(existing, mask))
