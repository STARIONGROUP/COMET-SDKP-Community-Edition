"""Unit tests for getProductTree()"""

import pytest

from comet_sdkp.Comet import InvalidParametersException, getProductTree


class TestGetProductTree:
    """Tests for getProductTree()"""

    def test_parent_comes_before_children(self, model):
        """Test the order"""
        names = [element.ShortName for element in getProductTree(model.iteration)]
        assert names == ["Sat", "Sat.Bat1", "Sat.Bat2"]

    def test_no_top_element_returns_empty_list(self, model):
        """Test an empty model"""
        model.iteration.TopElement = None
        assert getProductTree(model.iteration) == []

    def test_unknown_option_raises(self, model):
        """Test a typing error in the option"""
        with pytest.raises(InvalidParametersException, match="There is no option 'B'"):
            getProductTree(model.iteration, "B")
