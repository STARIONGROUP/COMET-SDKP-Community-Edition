"""Unit tests for the functions that return a table"""

import pytest

from comet_sdkp.Comet import (
    InvalidParametersException,
    getElementTable,
    getParameterTable,
    getProductTreeTable,
    getRequirementTable,
    getUsageTable,
)
from tests.unit.comet.fake_thing import Thing, make


class TestTables:
    """Tests for the functions that return a table"""

    def test_parameter_table(self, model):
        """Test the definitions and overrides, and the filters"""
        model.add_override(model.bat1, model.mass, "-")
        rows = getParameterTable(model.iteration)
        assert [(r["Element"], r["Value"]) for r in rows] == [
            ("Bat", 20.5),
            ("Sat", 100.0),
            ("Sat.Bat1", None),
        ]
        assert rows[0] == {
            "Element": "Bat",
            "Name": "The Bat",
            "Parameter": "m",
            "Option": None,
            "State": None,
            "Value": 20.5,
            "Published": None,
            "Unit": "kg",
            "Switch": "MANUAL",
            "Owner": "PWR",
        }
        missing = getParameterTable(model.iteration, missing=True)
        assert [r["Element"] for r in missing] == ["Sat.Bat1"]
        assert getParameterTable(model.iteration, ["l"]) == []
        with pytest.raises(InvalidParametersException, match="There is no parameter type 'x'"):
            getParameterTable(model.iteration, ["x"])

    def test_element_and_usage_table(self, model):
        """Test the elements, how often they are used, and the usages"""
        model.bat.Category = [model.equipment]
        model.bat2.ExcludeOption = [model.option]
        elements = getElementTable(model.iteration)
        assert [(r["Element"], r["Categories"], r["Usages"]) for r in elements] == [
            ("Bat", "EQT", 2),
            ("Sat", "", 0),
        ]
        usages = getUsageTable(model.iteration)
        assert [(r["Element"], r["Definition"], r["ExcludedOptions"]) for r in usages] == [
            ("Sat.Bat1", "Bat", ""),
            ("Sat.Bat2", "Bat", "A"),
        ]

    def test_product_tree_table(self, model):
        """Test that each parameter is a column"""
        rows = getProductTreeTable(model.iteration, ["m", "length"])
        assert [(r["Path"], r["m"], r["length"]) for r in rows] == [
            ("Sat", 100.0, None),
            ("Sat.Bat1", 20.5, None),
            ("Sat.Bat2", 20.5, None),
        ]

    def test_requirement_table(self, model):
        """Test the order, the group path, deprecated requirements and the parameter columns"""
        spec = make("RequirementsSpecification", "SR", IsDeprecated=False)
        outer = make("RequirementsGroup", "G1", Container=spec)
        inner = make("RequirementsGroup", "G2", Container=outer)
        status, owner = model.status, make("TextParameterType", "Owner")

        def requirement(name, group, deprecated=False, values=(), text=()):
            return make(
                "Requirement",
                name,
                Group=group,
                Owner=model.owner,
                IsDeprecated=deprecated,
                Definition=[Thing(Content=t) for t in text],
                ParameterValue=[Thing(ParameterType=t, Value=[v]) for t, v in values],
            )

        spec.Requirement = [
            requirement("R3", inner, values=[(status, "Open"), (owner, "Me")]),
            requirement("R2", None, text=["The satellite shall fly"]),
            requirement("R1", None, deprecated=True),
        ]
        model.iteration.RequirementsSpecification = [spec]

        rows = getRequirementTable(model.iteration)
        assert [(r["ShortName"], r["Group"], r["Text"], r["status"]) for r in rows] == [
            ("R2", None, "The satellite shall fly", None),
            ("R3", "G1/G2", None, "Open"),
        ]
        assert (rows[1]["Owner"], rows[1]["Owner (parameter)"]) == ("SYS", "Me")
        assert len(getRequirementTable(model.iteration, "SR", deprecated=True)) == 3
        with pytest.raises(InvalidParametersException, match="no requirements specification 'X'"):
            getRequirementTable(model.iteration, "X")
