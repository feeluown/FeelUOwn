from enum import Enum


class CommentSort(str, Enum):
    """Comment ranking requested from the provider."""

    hot = "hot"
    recommended = "recommended"
    latest = "latest"
