"""
Tables of a COMET model, and reading and writing them as Excel or CSV files.

A table is a list with a dict for each row, so it also works with pandas: pandas.DataFrame(rows).
This module is internal. Import the public functions from comet_sdkp.Comet.
"""

import csv
import importlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from comet_sdkp._model import (
    find_thing,
    get_used_parameter_types,
    getElements,
    getProductTree,
    getValue,
    kind_of,
    label_of,
    short_names,
    simplify,
    to_python,
    tree_path,
)
from comet_sdkp.CDP4Adaptor import InvalidParametersException

# The .NET namespaces can only be imported after comet_sdkp.CDP4Adaptor has loaded the libraries
# pylint: disable=wrong-import-order
from CDP4Common.EngineeringModelData import Iteration  # isort: skip


def getParameterTable(
    iteration: Iteration, parameters: Optional[List[str]] = None, missing: bool = False
) -> List[Dict[str, Any]]:
    """
    Gets all parameter values of the element definitions, and of the usages that override them.

    Args:
        iteration: The Iteration to use
        parameters: Only these parameter types, by name or short name
        missing: True for only the values that are not set

    Returns:
        A row for each value with Element, Name, Parameter, Option, State, Value, Published, Unit,
        Switch and Owner

    Raises:
        InvalidParametersException: If a parameter type does not exist
    """
    elements = [e for d in getElements(iteration) for e in (d, *d.ContainedElement)]
    wanted = None
    if parameters is not None:
        used = (get_used_parameter_types(iteration, elements, name) for name in parameters)
        wanted = set().union(*used)

    rows: List[Dict[str, Any]] = []
    for element in elements:
        is_usage = kind_of(element) == "ElementUsage"
        for parameter in element.ParameterOverride if is_usage else element.Parameter:
            if wanted is None or parameter.ParameterType.Iid.ToString() in wanted:
                rows.extend(_parameter_row(element, parameter, v) for v in parameter.ValueSet)
    if missing:
        rows = [row for row in rows if None in _to_list(row["Value"])]
    return rows


def getElementTable(iteration: Iteration) -> List[Dict[str, Any]]:
    """
    Gets all element definitions.

    Args:
        iteration: The Iteration to use

    Returns:
        A row for each element definition with Element, Name, Owner, Categories and Usages: how
        often it is used
    """
    used = Counter(
        usage.ElementDefinition.Iid.ToString()
        for definition in iteration.Element
        for usage in definition.ContainedElement
    )
    return [
        {
            "Element": element.ShortName,
            "Name": element.Name,
            "Owner": element.Owner.ShortName,
            "Categories": short_names(element.Category),
            "Usages": used[element.Iid.ToString()],
        }
        for element in getElements(iteration)
    ]


def getUsageTable(iteration: Iteration) -> List[Dict[str, Any]]:
    """
    Gets all element usages.

    Args:
        iteration: The Iteration to use

    Returns:
        A row for each usage with Element, Name, Definition, Owner, Categories and ExcludedOptions
    """
    return [
        {
            "Element": label_of(usage),
            "Name": usage.Name,
            "Definition": usage.ElementDefinition.ShortName,
            "Owner": usage.Owner.ShortName,
            "Categories": short_names(usage.Category),
            "ExcludedOptions": short_names(usage.ExcludeOption),
        }
        for definition in getElements(iteration)
        for usage in sorted(definition.ContainedElement, key=lambda u: u.ShortName.upper())
    ]


def getProductTreeTable(
    iteration: Iteration, parameters: List[str], option: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Gets the product tree with a column for each parameter. The values are in the unit of each
    parameter, which can differ between elements. Use getParameterTable to see the units.

    Args:
        iteration: The Iteration to use
        parameters: The parameter types for the columns, by name or short name
        option: The name or short name of the option. Default: the first option

    Returns:
        A row for each element with Path, Name, Level, Owner and the parameters

    Raises:
        InvalidParametersException: If a parameter type or option does not exist
    """
    tree = getProductTree(iteration, option)
    for parameter in parameters:
        get_used_parameter_types(iteration, tree, parameter)  # raises if there is more than one
    return [
        _add_parameters(
            {
                "Path": element.ShortName,
                "Name": element.Name,
                "Level": len(tree_path(element)),
                "Owner": element.Owner.ShortName,
            },
            {str(parameter): getValue(element, parameter) for parameter in parameters},
        )
        for element in tree
    ]


def getRequirementTable(
    iteration: Iteration, specification: Optional[str] = None, deprecated: bool = False
) -> List[Dict[str, Any]]:
    """
    Gets the requirements, sorted by specification, group and short name.

    Args:
        iteration: The Iteration to use
        specification: Only this requirements specification, by name or short name
        deprecated: True to include deprecated requirements

    Returns:
        A row for each requirement with Specification, Group, ShortName, Name, Text, Owner,
        Categories and a column for each parameter that is used in one of the requirements

    Raises:
        InvalidParametersException: If the specification does not exist
    """
    specifications = list(iteration.RequirementsSpecification)
    if specification is not None:
        specifications = [find_thing(specifications, specification, "requirements specification")]

    rows = []
    columns: Dict[str, None] = {}  # a dict and not a set, because it keeps the order
    for spec in specifications:
        for requirement in spec.Requirement:
            if (spec.IsDeprecated or requirement.IsDeprecated) and not deprecated:
                continue
            values = {
                v.ParameterType.ShortName: simplify(list(v.Value))
                for v in requirement.ParameterValue
            }
            definitions = list(requirement.Definition)
            row = _add_parameters(
                {
                    "Specification": spec.ShortName,
                    "Group": _group_path(requirement.Group),
                    "ShortName": requirement.ShortName,
                    "Name": requirement.Name,
                    "Text": definitions[0].Content if definitions else None,
                    "Owner": requirement.Owner.ShortName,
                    "Categories": short_names(requirement.Category),
                },
                values,
            )
            columns.update(dict.fromkeys(row))
            rows.append(row)
    rows.sort(key=lambda r: (r["Specification"], r["Group"] or "", r["ShortName"].upper()))
    return [{column: row.get(column) for column in columns} for row in rows]


def saveTable(rows: List[Dict[str, Any]], path: Union[str, Path]) -> None:
    """
    Saves a table to an Excel or CSV file. An existing file is replaced.

    Args:
        rows: The table: a list with a dict for each row, such as the result of getParameterTable
        path: The file to write, which must end with .xlsx or .csv. Excel needs the package openpyxl

    Raises:
        InvalidParametersException: If the table is empty, the file type is not supported or
            openpyxl is not installed
        OSError: If the file cannot be written, for example because it is open in Excel
    """
    if not rows:
        raise InvalidParametersException("The table is empty, there is nothing to save")
    columns = list(dict.fromkeys(column for row in rows for column in row))
    lines = [[_to_cell(row.get(column)) for column in columns] for row in rows]

    if _get_file_type(path) == ".csv":
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            csv.writer(file).writerows([columns, *lines])
        return

    workbook = _import_openpyxl().Workbook()
    sheet = workbook.active
    for row_number, line in enumerate([columns, *lines], start=1):
        for column_number, value in enumerate(line, start=1):
            cell = sheet.cell(row_number, column_number, value)
            if isinstance(value, str):
                cell.data_type = "s"  # otherwise a text that starts with = becomes a formula
    for number, column in enumerate(columns, start=1):
        width = max(len(str(line[number - 1] or "")) for line in [columns, *lines])
        sheet.column_dimensions[sheet.cell(1, number).column_letter].width = min(width + 3, 60)
        sheet.cell(1, number).style = "Headline 3"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    workbook.save(path)


def readTable(path: Union[str, Path], sheet: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Reads a table from an Excel or CSV file. The first row must contain the column names.

    Args:
        path: The file to read, which must end with .xlsx or .csv. Excel needs the package openpyxl
        sheet: The name of the Excel sheet. Default: the first sheet

    Returns:
        A dict for each row. Empty cells are None, and empty rows are left out. All values from a
        CSV file are text

    Raises:
        InvalidParametersException: If the file type is not supported, the sheet does not exist,
            openpyxl is not installed or the table is not correct
        OSError: If the file cannot be read
    """
    if _get_file_type(path) == ".csv":
        lines = _read_csv(path)
    else:
        workbook = _import_openpyxl().load_workbook(path, data_only=True)
        if sheet is not None and sheet not in workbook.sheetnames:
            raise InvalidParametersException(
                f"There is no sheet '{sheet}'. Available: {', '.join(workbook.sheetnames)}"
            )
        source = workbook[sheet] if sheet is not None else workbook.worksheets[0]
        lines = [list(line) for line in source.iter_rows(values_only=True)]
        workbook.close()

    columns = lines[0] if lines else []
    names = [str(column) for column in columns if column not in (None, "")]
    double = [name for name, count in Counter(names).items() if count > 1]
    if double:
        raise InvalidParametersException(f"These columns are there twice: {', '.join(double)}")
    for number, line in enumerate(lines[1:], start=2):
        if any(cell not in (None, "") for cell in line[len(columns) :]):
            raise InvalidParametersException(f"Row {number} has more cells than the first row")

    rows = [
        {str(c): (v if v != "" else None) for c, v in zip(columns, line) if c not in (None, "")}
        for line in lines[1:]
    ]
    return [row for row in rows if any(value is not None for value in row.values())]


def _read_csv(path: Union[str, Path]) -> List[List[Any]]:
    """
    Reads the lines of a CSV file. Excel uses ; as separator in countries with a decimal comma.

    Raises:
        InvalidParametersException: If the file is not saved as UTF-8
    """
    try:
        with open(path, newline="", encoding="utf-8-sig") as file:
            header = file.readline()
            file.seek(0)
            delimiter = ";" if ";" in header and "," not in header else ","
            return [list(line) for line in csv.reader(file, delimiter=delimiter)]
    except UnicodeDecodeError as e:
        raise InvalidParametersException(
            f"Could not read '{path}'. In Excel, save it as 'CSV UTF-8' or as .xlsx"
        ) from e


def _add_parameters(row: Dict[str, Any], values: Dict[str, Any]) -> Dict[str, Any]:
    """Adds parameters to a row. A parameter with the name of another column gets another name."""
    return {**row, **{f"{n} (parameter)" if n in row else n: v for n, v in values.items()}}


def _group_path(group: Any) -> Optional[str]:
    """Returns the short names of a requirements group and the groups that contain it."""
    names: List[str] = []
    while group is not None and kind_of(group) == "RequirementsGroup":
        names.insert(0, group.ShortName)
        group = group.Container
    return "/".join(names) or None


def _parameter_row(element: Any, parameter: Any, valueSet: Any) -> Dict[str, Any]:
    """Returns the row of getParameterTable for one value set."""
    return {
        "Element": label_of(element),
        "Name": element.Name,
        "Parameter": parameter.ParameterType.ShortName,
        "Option": valueSet.ActualOption.ShortName if valueSet.ActualOption is not None else None,
        "State": valueSet.ActualState.ShortName if valueSet.ActualState is not None else None,
        "Value": to_python(parameter, valueSet.ActualValue),
        "Published": to_python(parameter, valueSet.Published),
        "Unit": parameter.Scale.ShortName if parameter.Scale is not None else None,
        "Switch": valueSet.ValueSwitch.ToString(),
        "Owner": parameter.Owner.ShortName,
    }


def _to_list(value: Any) -> List[Any]:
    """Returns a list, also for a single value."""
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _to_cell(value: Any) -> Any:
    """Returns a value that fits in a table cell. Excel does not accept control characters."""
    if isinstance(value, (list, tuple)):
        value = "; ".join("-" if item is None else str(item) for item in value)
    if isinstance(value, str):
        return "".join(c for c in value if c >= " " or c in "\t\n\r")
    return value


def _get_file_type(path: Union[str, Path]) -> str:
    """
    Returns the extension of a table file.

    Raises:
        InvalidParametersException: If it is not .xlsx or .csv
    """
    extension = Path(path).suffix.lower()
    if extension not in (".xlsx", ".csv"):
        raise InvalidParametersException(f"'{path}' must end with .xlsx or .csv")
    return extension


def _import_openpyxl() -> Any:
    """
    Imports openpyxl, which is only needed for Excel files.

    Raises:
        InvalidParametersException: If it is not installed
    """
    try:
        return importlib.import_module("openpyxl")
    except ImportError as e:
        raise InvalidParametersException(
            "Excel files need the package openpyxl. Install it with: pip install openpyxl"
        ) from e
