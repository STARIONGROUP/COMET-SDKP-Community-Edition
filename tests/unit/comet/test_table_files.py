"""Unit tests for saveTable() and readTable()"""

from unittest.mock import patch

import pytest

from comet_sdkp.Comet import InvalidParametersException, readTable, saveTable


class TestTableFiles:
    """Tests for saveTable() and readTable()"""

    ROWS = [
        {"Element": "Bat", "Value": 20.5, "Note": "=1+1"},
        {"Element": "Sät", "Value": None, "Extra": [1, None]},
    ]

    def test_excel(self, tmp_path):
        """Test that Excel keeps numbers, and does not turn text into a formula"""
        pytest.importorskip("openpyxl")
        path = tmp_path / "table.xlsx"
        saveTable(self.ROWS, path)
        assert readTable(path) == [
            {"Element": "Bat", "Value": 20.5, "Note": "=1+1", "Extra": None},
            {"Element": "Sät", "Value": None, "Note": None, "Extra": "1; -"},
        ]
        with pytest.raises(InvalidParametersException, match="There is no sheet 'X'"):
            readTable(path, "X")

    def test_csv(self, tmp_path):
        """Test that all values from CSV are text"""
        path = str(tmp_path / "table.csv")
        saveTable(self.ROWS, path)
        rows = readTable(path)
        assert rows[0] == {"Element": "Bat", "Value": "20.5", "Note": "=1+1", "Extra": None}
        assert rows[1]["Element"] == "Sät"

    def test_csv_from_excel_with_a_decimal_comma(self, tmp_path):
        """Test the ; separator, and that a comma in a value is not cut off"""
        path = tmp_path / "table.csv"
        path.write_text("Element;New value\nBat;21,7\n", encoding="utf-8-sig")
        assert readTable(path) == [{"Element": "Bat", "New value": "21,7"}]

    @pytest.mark.parametrize(
        "text, message",
        [
            ("A,B\n1,2,3\n", "Row 2 has more cells"),
            ("A,A\n1,2\n", "there twice: A"),
        ],
    )
    def test_table_that_is_not_correct_raises(self, tmp_path, text, message):
        """Test that no data is lost silently"""
        path = tmp_path / "table.csv"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(InvalidParametersException, match=message):
            readTable(path)

    def test_csv_with_another_encoding_raises(self, tmp_path):
        """Test the default CSV format of Excel"""
        path = tmp_path / "table.csv"
        path.write_text("Element\nS\u00e4t\n", encoding="cp1252")
        with pytest.raises(InvalidParametersException, match="CSV UTF-8"):
            readTable(path)

    def test_control_characters_are_removed(self, tmp_path):
        """Test text that was copied from Word or PDF"""
        pytest.importorskip("openpyxl")
        path = tmp_path / "table.xlsx"
        saveTable([{"Text": "a\x0bb"}], path)
        assert readTable(path) == [{"Text": "ab"}]

    def test_wrong_file_raises(self, tmp_path):
        """Test an empty table and an unknown file type"""
        with pytest.raises(InvalidParametersException, match="empty"):
            saveTable([], tmp_path / "table.csv")
        with pytest.raises(InvalidParametersException, match="must end with .xlsx or .csv"):
            saveTable(self.ROWS, tmp_path / "table.doc")

    def test_missing_openpyxl_raises(self, tmp_path):
        """Test that the user is told what to install"""
        with patch("comet_sdkp._tables.importlib.import_module", side_effect=ImportError()):
            with pytest.raises(InvalidParametersException, match="pip install openpyxl"):
                saveTable(self.ROWS, tmp_path / "table.xlsx")
