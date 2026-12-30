"""Unit tests for the names of the methods, and for finding things by name or short name"""

import re

import pytest

from comet_sdkp import Comet as module
from comet_sdkp.Comet import (
    Comet,
    getElements,
    getParameterTable,
    getProductTree,
    getProductTreeTable,
    getRequirementTable,
    getValue,
    rollUp,
)
from tests.unit.comet.fake_thing import make, make_value_set


def to_snake_case(name):
    """Convert getValue to get_value"""
    return re.sub(r"(?<!^)([A-Z])", r"_\1", name).lower()


class TestNames:
    """Tests that the user is free to choose a style and a name"""

    @pytest.mark.parametrize("name", [n for n in module.__all__ if re.match(r"[a-z]+[A-Z]", n)])
    def test_function_has_python_style_name(self, name):
        """Test that a new function also gets a Python style name"""
        assert to_snake_case(name) in module.__all__
        assert getattr(module, to_snake_case(name)) is getattr(module, name)

    @pytest.mark.parametrize("name", [n for n in dir(Comet) if re.match(r"[a-z]+[A-Z]", n)])
    def test_method_has_python_style_name(self, name):
        """Test that a new method also gets a Python style name"""
        assert getattr(Comet, to_snake_case(name)) is getattr(Comet, name)

    def test_everything_is_found_by_name_and_short_name(self, model, comet):
        """Test every argument that is a name. The full names in the fake model start with The"""
        on = make("ActualFiniteState", "On")
        sets = (make_value_set("5", model.option, on),)
        radio = model.add_element("Radio", model.owner, l=sets)
        radio.Category = [model.equipment]
        spec = make("RequirementsSpecification", "SR", IsDeprecated=False, Requirement=[])
        model.iteration.RequirementsSpecification = [spec]

        calls = {
            "category": (lambda n: getElements(model.iteration, category=n), "EQT"),
            "owner": (lambda n: getElements(model.iteration, owner=n), "SYS"),
            "option": (lambda n: len(getProductTree(model.iteration, n)), "A"),
            "option of a value": (lambda n: getValue(radio, "l", option=n), "A"),
            "state": (lambda n: getValue(radio, "l", state=n), "On"),
            "specification": (lambda n: getRequirementTable(model.iteration, n), "SR"),
            "element to save": (
                lambda n: comet.saveValue(model.iteration, n, "m", 1)[0][-1],
                "Bat",
            ),
        }
        for description, (call, short_name) in calls.items():
            assert call(short_name) == call(f"The {short_name}"), description

        assert getValue(model.bat, "m") == getValue(model.bat, "mass")
        assert rollUp(model.iteration, "m") == rollUp(model.iteration, "mass")
        assert getParameterTable(model.iteration, ["m"]) == getParameterTable(
            model.iteration, ["mass"]
        )
        assert getProductTreeTable(model.iteration, ["mass"])[0]["mass"] == 100
