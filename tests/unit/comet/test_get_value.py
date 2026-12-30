"""Unit tests for getValue()"""

import pytest

from comet_sdkp.Comet import InvalidParametersException, getProductTree, getValue
from tests.unit.comet.fake_thing import make, make_value_set


class TestGetValue:
    """Tests for getValue()"""

    def test_number(self, model):
        """Test every kind of element, by short name, name and another case"""
        nested = getProductTree(model.iteration)[1]
        for element in (model.bat, model.bat1, nested):
            for name in ("m", "mass", "Mass"):
                assert getValue(element, name) == 20.5

    def test_missing_value_is_none(self, model):
        """Test a value that is not set, and an element without the parameter"""
        model.bat.Parameter[0].ValueSet[0].ActualValue = ["-"]
        assert getValue(model.bat, "m") is None
        assert getValue(model.bat, "l") is None

    def test_unknown_parameter_type_raises(self, model):
        """Test that a typing error does not give None"""
        with pytest.raises(InvalidParametersException, match="There is no parameter type 'masss'"):
            getValue(model.bat, "masss")

    def test_invalid_number_raises(self, model):
        """Test text in a number parameter"""
        model.bat.Parameter[0].ValueSet[0].ActualValue = ["TBD"]
        with pytest.raises(InvalidParametersException, match="Bat.m: 'TBD' is not a number"):
            getValue(model.bat, "m")

    def test_other_types(self, model):
        """Test text and bool"""
        model.add_parameter(model.bat.Parameter, model.shape, model.owner, "Box")
        assert getValue(model.bat, "shape") == "Box"
        flag = model.add_parameter(model.bat.Parameter, model.flag, model.owner, "True")
        assert getValue(model.bat, "flag") is True
        flag.ValueSet[0].ActualValue = ["false"]
        assert getValue(model.bat, "flag") is False
        flag.ValueSet[0].ActualValue = ["TBD"]
        with pytest.raises(InvalidParametersException, match="Bat.flag: 'TBD' is not a bool"):
            getValue(model.bat, "flag")

    def test_components_give_a_list(self, model):
        """Test a compound parameter type, which has a value for each component"""
        model.add_parameter(model.bat.Parameter, model.position, model.owner, ["1.5", "-"])
        assert getValue(model.bat, "pos") == [1.5, None]

    def test_override_of_a_usage(self, model):
        """Test that the override goes before the value of the definition"""
        model.add_override(model.bat1, model.mass, "33")
        assert getValue(model.bat1, "m") == 33
        assert getValue(model.bat2, "m") == 20.5

    def test_names_that_differ_only_in_case(self, model):
        """Test that m (mass) and M (torque) are never mixed up"""
        assert getValue(model.bat, "M") is None
        model.add_parameter(model.bat.Parameter, model.torque, model.owner, "7")
        model.add_override(model.bat1, model.mass, "33")
        for element in (model.bat1, getProductTree(model.iteration)[1]):
            assert getValue(element, "M") == 7
            assert getValue(element, "m") == 33

    def test_option_or_state_that_is_not_used_raises(self, model):
        """Test that an option or state is not ignored"""
        with pytest.raises(InvalidParametersException, match="not have a value for each option"):
            getValue(model.bat, "m", option="A")
        with pytest.raises(InvalidParametersException, match="not have a value for each state"):
            getValue(model.bat, "m", state="On")

    @pytest.mark.parametrize("text", ["1_000", "Infinity", "nan", "21,7", "1e999", "0x10"])
    def test_text_that_only_looks_like_a_number_raises(self, model, text):
        """Test text that float() accepts, but COMET does not"""
        model.bat.Parameter[0].ValueSet[0].ActualValue = [text]
        with pytest.raises(InvalidParametersException, match="is not a number"):
            getValue(model.bat, "m")

    def test_state_dependent_value(self, model):
        """Test a value for each state"""
        on, off = make("ActualFiniteState", "On"), make("ActualFiniteState", "Off")
        sets = (make_value_set("5", state=on), make_value_set("1", state=off))
        element = model.add_element("Radio", model.owner, m=sets)
        assert getValue(element, "m", state="on") == 5
        with pytest.raises(InvalidParametersException, match="Available: On; Off"):
            getValue(element, "m")
        with pytest.raises(InvalidParametersException, match="There is no state 'Idle'"):
            getValue(element, "m", state="Idle")

    def test_published_value(self, model):
        """Test the published value"""
        model.bat.Parameter[0].ValueSet[0].Published = ["19"]
        assert getValue(model.bat, "m", published=True) == 19
