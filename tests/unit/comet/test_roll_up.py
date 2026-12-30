"""Unit tests for rollUp()"""

import pytest

from comet_sdkp.Comet import InvalidParametersException, rollUp


class TestRollUp:
    """Tests for rollUp()"""

    def test_total_of_the_parts(self, model):
        """Test that only the lowest elements count"""
        rows = rollUp(model.iteration, "m")
        assert [(r["Path"], r["Level"], r["Total"], r["Missing"]) for r in rows] == [
            ("Sat", 0, 41.0, 0),
            ("Sat.Bat1", 1, 20.5, 0),
            ("Sat.Bat2", 1, 20.5, 0),
        ]
        assert rows[0]["Unit"] == "kg"

    def test_different_units_raise(self, model):
        """Test that kg and g are not added up"""
        camera = model.add_element("Cam", model.owner, m="500")
        camera.Parameter[0].Scale = model.gram
        nested = model.nested([model.add_usage(model.sat, "Cam", camera)], camera)
        model.tree = lambda tree=[*model.tree(), nested]: tree
        with pytest.raises(InvalidParametersException, match="different units: kg .*, g .*Cam"):
            rollUp(model.iteration, "m")

    def test_usages_with_the_same_name_both_count(self, model):
        """Test that a double short name does not lose a value"""
        model.bat2.ShortName = "Bat1"
        assert rollUp(model.iteration, "m")[0]["Total"] == 41.0

    def test_missing_values_are_counted(self, model):
        """Test that an incomplete total is visible"""
        model.bat.Parameter[0].ValueSet[0].ActualValue = ["-"]
        top = rollUp(model.iteration, "m")[0]
        assert (top["Total"], top["Missing"]) == (0.0, 2)

    def test_text_parameter_raises(self, model):
        """Test a parameter that is not a number"""
        model.add_parameter(model.bat.Parameter, model.shape, model.owner, "Box")
        with pytest.raises(InvalidParametersException, match="'Box' is not a number"):
            rollUp(model.iteration, "shape")
