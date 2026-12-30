"""
A way to say if a text is a name or a short name, for when it can be both.

This module is internal. Import the public functions from comet_sdkp.Comet.
"""

from typing import Any


class SearchText(str):
    """
    A text that is only compared with one property of a thing: "Name" or "ShortName". A normal text
    is compared with both.
    """

    field: str

    def __new__(cls, text: str, field: str) -> "SearchText":
        """Creates the text. This is not done in __init__, because a str cannot be changed."""
        instance = super().__new__(cls, text)
        instance.field = field
        return instance

    # It must not be equal to a normal text, because both can be a key in the same dict

    def __eq__(self, other: Any) -> bool:
        """Compares the text and the property."""
        if not isinstance(other, SearchText):
            return False
        return (str(self), self.field) == (str(other), other.field)

    def __ne__(self, other: Any) -> bool:
        """Compares the text and the property."""
        return not self == other

    def __hash__(self) -> int:
        """Combines the text and the property."""
        return hash((str(self), self.field))


def byName(name: str) -> str:
    """
    Says that a text is a name, and not a short name. Use it in every place where you give a name.

    Args:
        name: The name, for example "acceleration"

    Returns:
        The text to use, for example getValue(element, byName("acceleration"))
    """
    return SearchText(name, "Name")


def byShortName(shortName: str) -> str:
    """
    Says that a text is a short name, and not a name. Use it in every place where you give a name.

    Args:
        shortName: The short name, for example "a"

    Returns:
        The text to use, for example getValue(element, byShortName("a"))
    """
    return SearchText(shortName, "ShortName")
