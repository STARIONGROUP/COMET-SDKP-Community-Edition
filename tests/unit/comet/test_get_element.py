"""Unit tests for getElement() and getElements()"""

import pytest

from comet_sdkp.Comet import InvalidParametersException, getElement, getElements


class TestGetElement:
    """Tests for getElement() and getElements()"""

    def test_finds_definition_and_usage(self, model):
        """Test short name, name, another case and a usage"""
        assert getElement(model.iteration, "Bat") is model.bat
        assert getElement(model.iteration, "The Bat") is model.bat
        assert getElement(model.iteration, "bat") is model.bat
        assert getElement(model.iteration, "Sat.Bat2") is model.bat2

    def test_name_with_a_dot(self, model):
        """Test that a dot in a name is not always seen as the start of a usage"""
        red = model.add_element("IPPM", model.owner)
        red.Name = "IPPM (1 Nom. + 1 Red.)"
        inside = model.add_usage(red, "Bat3", model.bat)
        assert getElement(model.iteration, "IPPM (1 Nom. + 1 Red.)") is red
        assert getElement(model.iteration, "IPPM (1 Nom. + 1 Red.).Bat3") is inside
        assert getElement(model.iteration, "The Sat.The Bat2") is model.bat2
        with pytest.raises(InvalidParametersException, match="There is no element 'Satt.Bat1'"):
            getElement(model.iteration, "Satt.Bat1")

    def test_exact_match_goes_first(self, model):
        """Test two names that only differ in case"""
        other = model.add_element("BAT", model.owner)
        assert getElement(model.iteration, "BAT") is other
        assert getElement(model.iteration, "Bat") is model.bat

    def test_ambiguous_name_raises(self, model):
        """Test that the function never guesses"""
        model.add_element("X", model.owner).Name = "The Bat"
        with pytest.raises(InvalidParametersException, match="more than one element 'The Bat'"):
            getElement(model.iteration, "The Bat")

    def test_unknown_element_raises(self, model):
        """Test a typing error"""
        with pytest.raises(InvalidParametersException, match="There is no element 'Batt'"):
            getElement(model.iteration, "Batt")
        with pytest.raises(InvalidParametersException, match="There is no usage 'Bat9'"):
            getElement(model.iteration, "Sat.Bat9")

    def test_get_elements_filters(self, model):
        """Test sorting and the filters on category and owner"""
        model.bat.Category = [model.equipment]
        assert getElements(model.iteration) == [model.bat, model.sat]
        assert getElements(model.iteration, category="EQT") == [model.bat]
        assert getElements(model.iteration, owner="SYS") == [model.sat]
        assert getElements(model.iteration, "EQT", "SYS") == []

    def test_get_elements_unknown_filter_raises(self, model):
        """Test that a typing error does not give an empty list"""
        with pytest.raises(InvalidParametersException, match="There is no category 'EQTT'"):
            getElements(model.iteration, category="EQTT")
        with pytest.raises(InvalidParametersException, match="There is no domain 'XYZ'"):
            getElements(model.iteration, owner="XYZ")
