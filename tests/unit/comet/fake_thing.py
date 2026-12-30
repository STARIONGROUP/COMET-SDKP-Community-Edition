"""Fake .NET objects for the unit tests of comet_sdkp.Comet"""

from types import SimpleNamespace
from unittest.mock import MagicMock


class Thing(SimpleNamespace):
    """A fake .NET object. Like a real one, it is only equal to itself and can be a dict key"""

    __eq__ = object.__eq__
    __hash__ = object.__hash__


def make(kind, short_name, **properties):
    """Create a fake .NET object"""
    text = Thing(ToString=lambda: kind)
    iid = f"{kind}-{short_name}-{make.count}"
    make.count += 1
    defaults = {
        "ClassKind": text,
        "ShortName": short_name,
        "Name": f"The {short_name}",
        "Iid": MagicMock(ToString=MagicMock(return_value=iid)),
        "Category": [],
        "Container": None,
    }
    return Thing(**{**defaults, **properties})


make.count = 0


def make_value_set(value="-", option=None, state=None, published="-"):
    """Create a fake value set. A list is used for a parameter with several components"""
    values = value if isinstance(value, list) else [value]
    value_set = make("ParameterValueSet", "vs")
    value_set.Manual = value_set.ActualValue = values
    value_set.Computed = value_set.Reference = ["-"] * len(values)
    value_set.Published = [published] * len(values)
    value_set.ValueSwitch = Thing(ToString=lambda: "MANUAL")
    value_set.ActualOption, value_set.ActualState = option, state
    value_set.Clone = MagicMock(return_value=Thing(original=value_set))
    return value_set
