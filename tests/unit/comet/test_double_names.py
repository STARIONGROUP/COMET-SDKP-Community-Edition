"""Unit tests for a name that fits more than one thing"""

import pytest

from comet_sdkp.Comet import (
    InvalidParametersException,
    byName,
    byShortName,
    getElement,
    getParameterTable,
    getProductTreeTable,
    getValue,
    rollUp,
)
from tests.unit.comet.fake_thing import make


class TestDoubleNames:
    """Tests that a method never chooses silently between two things"""

    @pytest.fixture
    def other(self, model):
        """Provides an element whose name is the short name of the battery"""
        element = model.add_element("Bat_old", model.owner, m="7")
        element.Name = "Bat"
        return element

    @pytest.fixture
    def second_mass(self, model):
        """Provides a second parameter type with the short name of mass"""
        parameter_type = make("SimpleQuantityKind", "m", Name="metre", IsDeprecated=False)
        model.library.ParameterType.append(parameter_type)
        return parameter_type

    def test_same_name_and_short_name_is_one_thing(self, model):
        """Test the most common case"""
        model.bat.Name = "Bat"
        assert getElement(model.iteration, "Bat") is model.bat

    def test_short_name_of_one_is_name_of_another(self, model, other):
        """Test that the user must say which one, and how"""
        with pytest.raises(InvalidParametersException) as exc_info:
            getElement(model.iteration, "Bat")
        assert "more than one element 'Bat': Bat (The Bat), Bat_old (Bat)" in str(exc_info.value)
        assert "byShortName('...') or byName('...')" in str(exc_info.value)

        assert getElement(model.iteration, byShortName("Bat")) is model.bat
        assert getElement(model.iteration, byName("Bat")) is other
        assert getElement(model.iteration, "Bat_old") is other
        assert getElement(model.iteration, "The Bat") is model.bat

    def test_two_things_with_the_same_name(self, model, other):
        """Test that the short name still works"""
        other.Name = "The Bat"
        with pytest.raises(InvalidParametersException, match="more than one element 'The Bat'"):
            getElement(model.iteration, byName("The Bat"))
        assert getElement(model.iteration, "Bat") is model.bat

    def test_same_name_and_same_short_name(self, model):
        """Test that the advice is possible"""
        model.bat2.ShortName, model.bat2.Name = model.bat1.ShortName, model.bat1.Name
        with pytest.raises(InvalidParametersException, match="so rename one in COMET"):
            getElement(model.iteration, "Sat.Bat1")

    def test_wrong_kind_of_name_is_not_found(self, model):
        """Test that byName and byShortName do not look at the other property"""
        with pytest.raises(InvalidParametersException, match="There is no element 'Bat'") as info:
            getElement(model.iteration, byName("Bat"))
        assert "Available: The Bat, The Sat" in str(info.value)  # and not the short name Bat
        with pytest.raises(InvalidParametersException, match="There is no element 'The Bat'"):
            getElement(model.iteration, byShortName("The Bat"))

    def test_usage_by_one_kind_of_name(self, model, other):
        """Test that both parts of a usage are found by the same kind of name"""
        assert getElement(model.iteration, byShortName("Sat.Bat1")) is model.bat1
        assert getElement(model.iteration, byName("The Sat.The Bat1")) is model.bat1

    def test_nothing_is_saved_for_a_double_name(self, model, comet, other):
        """Test the worst that could happen: saving in the wrong element"""
        with pytest.raises(InvalidParametersException, match="more than one element 'Bat'"):
            comet.saveValue(model.iteration, "Bat", "m", 1)
        comet.write.assert_not_called()

        changes = {(byShortName("Bat"), "m"): 1, (byName("Bat"), "m"): 2}
        assert len(changes) == 2  # they are two different keys
        assert comet.saveValues(model.iteration, changes) == [
            "Bat.m: 20.5 -> 1",
            "Bat_old.m: 7 -> 2",
        ]

    def test_not_deprecated_goes_first(self, model, second_mass):
        """Test an old and a new parameter type in one element"""
        model.add_parameter(model.bat.Parameter, second_mass, model.owner, "3")
        with pytest.raises(InvalidParametersException, match="more than one parameter 'm'"):
            getValue(model.bat, "m")
        second_mass.IsDeprecated = True
        assert getValue(model.bat, "m") == 20.5
        assert getValue(model.bat, byName("metre")) == 3

    def test_element_with_one_of_two_types(self, model, second_mass):
        """Test that an element with only one of them is clear, also if that one is deprecated"""
        second_mass.IsDeprecated = True
        radio = model.add_element("Radio", model.owner)
        model.add_parameter(radio.Parameter, second_mass, model.owner, "3")
        assert getValue(radio, "m") == 3

    def test_different_types_are_not_added_up(self, model, second_mass):
        """Test that two parameter types with one short name do not end up in one total or column"""
        radio = model.add_element("Radio", model.owner)
        model.add_parameter(radio.Parameter, second_mass, model.owner, "3")
        nested = model.nested([model.add_usage(model.sat, "Radio", radio)], radio)
        model.tree = lambda tree=[*model.tree(), nested]: tree

        for call in (
            lambda name: rollUp(model.iteration, name),
            lambda name: getProductTreeTable(model.iteration, [name]),
            lambda name: getParameterTable(model.iteration, [name]),
        ):
            with pytest.raises(
                InvalidParametersException, match="m \\(mass\\), m \\(metre\\)|metre"
            ):
                call("m")
            assert call(byName("mass"))
        assert rollUp(model.iteration, byName("mass"))[0]["Total"] == 41
        assert getProductTreeTable(model.iteration, [byName("mass")])[0]["mass"] == 100
