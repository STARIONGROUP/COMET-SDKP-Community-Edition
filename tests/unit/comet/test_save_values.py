"""Unit tests for saveValue() and saveValues()"""

import pytest

from comet_sdkp.Comet import (
    Comet,
    InvalidParametersException,
    ParameterSwitchKind,
    SessionException,
    getProductTree,
)
from tests.unit.comet.fake_thing import Thing


class TestSaveValues:
    """Tests for saveValue() and saveValues()"""

    def test_saves_a_changed_copy(self, model, comet):
        """Test that a copy is changed, added to the transaction and written"""
        value_set = model.bat.Parameter[0].ValueSet[0]
        assert comet.saveValue(model.iteration, "Bat", "mass", 21.7) == ["Bat.mass: 20.5 -> 21.7"]

        clone = value_set.Clone.return_value
        value_set.Clone.assert_called_once_with(False)
        assert comet.set_value.call_args.args[0] is clone
        assert comet.set_value.call_args.args[1] is ParameterSwitchKind.MANUAL
        assert comet.set_value.call_args.args[2] == ["21.7"]
        comet.transaction.CreateOrUpdate.assert_called_once_with(clone)
        comet.write.assert_called_once_with(comet.transaction)

    @pytest.mark.parametrize("kind", ["COMPUTED", "REFERENCE"])
    def test_switch_kind(self, model, comet, kind):
        """Test that the chosen value is set, also if the manual value is the same"""
        assert comet.saveValue(model.iteration, "Bat", "m", "20.5", switch=kind)
        assert comet.set_value.call_args.args[1] is getattr(ParameterSwitchKind, kind)

    def test_same_value_with_another_switch_is_written(self, model, comet):
        """Test that the value also becomes the actual value"""
        model.bat.Parameter[0].ValueSet[0].ValueSwitch = Thing(ToString=lambda: "REFERENCE")
        assert comet.saveValue(model.iteration, "Bat", "m", "20.5") == ["Bat.m: 20.5 -> 20.5"]

    def test_several_values_in_one_transaction(self, model, comet):
        """Test that all values are written together"""
        changes = {("Bat", "m"): 1, ("Sat", "m"): 2}
        assert len(comet.saveValues(model.iteration, changes)) == 2
        assert comet.transaction.CreateOrUpdate.call_count == 2
        comet.write.assert_called_once()

    def test_check_only_does_not_write(self, model, comet):
        """Test check"""
        assert comet.saveValue(model.iteration, "Bat", "m", 1, check=True)
        comet.write.assert_not_called()

    def test_same_value_is_not_written(self, model, comet):
        """Test that nothing is sent when nothing changes"""
        assert comet.saveValue(model.iteration, "Bat", "m", "20.5") == []
        comet.write.assert_not_called()

    def test_nested_element(self, model, comet):
        """Test an element from getProductTree: the top element, and a usage with an override"""
        model.add_override(model.bat1, model.mass, "33")
        top, bat1, _ = getProductTree(model.iteration)
        assert comet.saveValue(model.iteration, top, "m", 5) == ["Sat.m: 100 -> 5"]
        assert comet.saveValue(model.iteration, bat1, "m", 5) == ["Sat.Bat1.m: 33 -> 5"]

    def test_all_problems_are_listed_and_nothing_is_saved(self, model, comet):
        """Test all or nothing"""
        model.validator.Validate.side_effect = lambda text, *_: "bad" if text == "abc" else None
        changes = {
            ("Sat", "m"): 5,
            ("Batt", "m"): 1,
            ("Bat", "masss"): 1,
            ("Bat", "l"): 1,
            ("Bat", "shape"): "abc",
        }
        model.add_parameter(model.bat.Parameter, model.shape, model.power, "Box")
        with pytest.raises(InvalidParametersException) as exc_info:
            comet.saveValues(model.iteration, changes)
        message = str(exc_info.value)
        assert message.startswith("Nothing was saved:")
        assert "There is no element 'Batt'" in message
        assert "There is no parameter type 'masss'" in message
        assert "Bat.l: the element does not have this parameter" in message
        assert "Bat.shape: 'abc' is not valid. bad" in message
        comet.write.assert_not_called()

    @pytest.mark.parametrize(
        "value", [None, "", " ", float("nan"), "Infinity", "21,7", "1_000", "abc", True, [1, 2]]
    )
    def test_wrong_value_raises(self, model, comet, value):
        """Test an empty value, a number that is not valid and too many values"""
        with pytest.raises(InvalidParametersException, match="Bat.m"):
            comet.saveValue(model.iteration, "Bat", "m", value)

    def test_one_value_with_two_different_numbers_raises(self, model, comet):
        """Test the same value by its short name and by its name"""
        with pytest.raises(InvalidParametersException, match="this is the same value as Bat.m"):
            comet.saveValues(model.iteration, {("Bat", "m"): 1, ("The Bat", "mass"): 2})

    def test_usage_without_override_raises(self, model, comet):
        """Test that a usage does not silently change its definition, and so all other usages"""
        nested = getProductTree(model.iteration)[1]
        for element in ("Sat.Bat1", model.bat1, nested):
            with pytest.raises(InvalidParametersException, match="Use 'Bat' to change the value"):
                comet.saveValue(model.iteration, element, "m", 1)
        comet.write.assert_not_called()

    def test_option_that_is_not_used_raises(self, model, comet):
        """Test that a value for one option does not change all options"""
        with pytest.raises(InvalidParametersException, match="not have a value for each option"):
            comet.saveValue(model.iteration, "Bat", "m", 1, option="A")

    def test_usage_with_override(self, model, comet):
        """Test that only the override is changed"""
        override = model.add_override(model.bat1, model.mass, "3")
        assert comet.saveValue(model.iteration, "Sat.Bat1", "m", 1) == ["Sat.Bat1.m: 3 -> 1"]
        override.ValueSet[0].Clone.assert_called_once_with(False)

    def test_no_permission_raises(self, model, comet):
        """Test a value of another domain"""
        comet.session.PermissionService.CanWrite.return_value = False
        with pytest.raises(InvalidParametersException, match="not allowed.*owned by PWR"):
            comet.saveValue(model.iteration, "Bat", "m", 1)

    def test_frozen_iteration_raises(self, model, comet):
        """Test an iteration that cannot be changed"""
        model.iteration.IterationSetup.FrozenOn = "2026"
        with pytest.raises(InvalidParametersException, match="frozen"):
            comet.saveValue(model.iteration, "Bat", "m", 1)

    def test_server_error_raises(self, model, comet):
        """Test that an error string of write() becomes an exception that does not promise too much"""
        comet.write.return_value = "timeout\n at X"
        with pytest.raises(SessionException) as exc_info:
            comet.saveValue(model.iteration, "Bat", "m", 1)
        assert str(exc_info.value) == (
            "Saving failed: timeout. Check in COMET if the values were changed"
        )

    def test_wrong_arguments_raise(self, model, comet):
        """Test the switch kind, the key and a closed session"""
        with pytest.raises(InvalidParametersException, match="switch must be one of"):
            comet.saveValue(model.iteration, "Bat", "m", 1, switch="AUTO")
        with pytest.raises(InvalidParametersException, match="must be \\(element, parameter\\)"):
            comet.saveValues(model.iteration, {"Bat": 1})
        with pytest.raises(SessionException, match="not open"):
            Comet().saveValue(model.iteration, "Bat", "m", 1)
