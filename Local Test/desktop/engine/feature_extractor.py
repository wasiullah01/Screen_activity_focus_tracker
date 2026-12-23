from __future__ import annotations

from PIL import Image, ImageStat


def extract_features(image: Image.Image) -> dict[str, float | int]:
    """Extract basic visual features for a separately supplied classifier."""
    thumbnail = image.convert("RGB").resize((64, 64))
    brightness = ImageStat.Stat(thumbnail.convert("L")).mean[0] / 255
    color_means = ImageStat.Stat(thumbnail).mean
    return {
        "width": image.width,
        "height": image.height,
        "brightness": brightness,
        "red_mean": color_means[0] / 255,
        "green_mean": color_means[1] / 255,
        "blue_mean": color_means[2] / 255,
    }
