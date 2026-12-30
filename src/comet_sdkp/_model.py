"""
Finds and reads things in a COMET model: elements, the product tree and values.

This module is internal. Import the public functions from comet_sdkp.Comet.
"""

import difflib
import math
import re
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from comet_sdkp._search_text import SearchText
from comet_sdkp.CDP4Adaptor import InvalidParametersException

# The .NET namespaces can only be imported after comet_sdkp.CDP4Adaptor has loaded the libraries
# pylint: disable=wrong-import-order
from CDP4Common.EngineeringModelData import Iteration, NestedElement  # isort: skip
from CDP4Common.Helpers import (  # isort: skip
    NestedElementTreeGenerator,
    ParameterValueValidator,
)
from CDP4Common.SiteDirectoryData import (  # isort: skip
    CategorizableThingExtensions,
    EngineeringModelSetup,
)

# The property of a value set for each ParameterSwitchKind
VALUE_FIELDS = {"MANUAL": "Manual", "COMPUTED": "Computed", "REFERENCE": "Reference"}

_QUANTITY_KINDS = ("SimpleQuantityKind", "DerivedQuantityKind", "SpecializedQuantityKind")
_COMPOUND_KINDS = ("CompoundParameterType", "ArrayParameterType")

# Digits with a point, as COMET stores them. float() also accepts "1_000", "nan" and "infinity"
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", re.ASCII)

# The Iids of the parameter types that were found before, because reading them all is slow
_parameter_type_ids: Dict[Tuple[str, str], Set[str]] = {}


def getElement(iteration: Iteration, name: str) -> Any:
    """
    Finds an element definition or an element usage.

    Args:
        iteration: The Iteration to search
        name: The name or short name of an element definition ("Bat"), or for a usage the
            element that contains it, a dot and the usage itself ("Sat.Bat")

    Returns:
        The ElementDefinition or ElementUsage

    Raises:
        InvalidParametersException: If the element does not exist, or the name fits more than one
    """
    if not _best_matches(iteration.Element, name):
        # The name of an element can also contain a dot, so try every dot
        for dot in (index for index, character in enumerate(name) if character == "."):
            before, after = _same_kind(name, name[:dot]), _same_kind(name, name[dot + 1 :])
            if _best_matches(iteration.Element, before):
                container = find_thing(iteration.Element, before, "element")
                return find_thing(container.ContainedElement, after, "usage")
    return find_thing(iteration.Element, name, "element")


def getElements(
    iteration: Iteration, category: Optional[str] = None, owner: Optional[str] = None
) -> List[Any]:
    """
    Gets the element definitions, sorted by short name.

    Args:
        iteration: The Iteration to search
        category: Only elements with this category or with a category below it
        owner: Only elements that are owned by this domain of expertise

    Returns:
        List of ElementDefinition

    Raises:
        InvalidParametersException: If the category or owner does not exist
    """
    elements = sorted(iteration.Element, key=lambda e: e.ShortName.upper())
    if category is not None:
        wanted = find_thing(get_reference_data(iteration, "DefinedCategory"), category, "category")
        elements = [
            e
            for e in elements
            if any(c.Iid == wanted.Iid for c in CategorizableThingExtensions.GetAllCategories(e))
        ]
    if owner is not None:
        domain = find_thing(get_model_setup(iteration).ActiveDomain, owner, "domain")
        elements = [e for e in elements if e.Owner.Iid == domain.Iid]
    return elements


def getProductTree(iteration: Iteration, option: Optional[str] = None) -> List[NestedElement]:
    """
    Gets the product tree of an option. Every element comes after the element it is part of.

    Args:
        iteration: The Iteration to use
        option: The name or short name of the option. Default: the first option

    Returns:
        List of NestedElement. Empty if the iteration has no top element

    Raises:
        InvalidParametersException: If the option does not exist
    """
    selected = (
        iteration.Option[0] if option is None else find_thing(iteration.Option, option, "option")
    )
    if iteration.TopElement is None:
        return []
    tree = NestedElementTreeGenerator().GenerateNestedElements(selected, iteration.TopElement)
    return sorted(tree, key=tree_path)


def getValue(
    element: Any,
    parameter: str,
    option: Optional[str] = None,
    state: Optional[str] = None,
    *,
    published: bool = False,
) -> Any:
    """
    Gets a value as a normal Python value.

    Args:
        element: An element from getProductTree, getElement or getElements
        parameter: The name or short name of the parameter type
        option: The option, only needed if the parameter has a value per option
        state: The state, only needed if the parameter has a value per state
        published: True for the published value instead of the actual value

    Returns:
        A number, bool or text, or a list of these for a parameter with several components. None if
        the element does not have the parameter or if the value is not set

    Raises:
        InvalidParametersException: If the parameter type does not exist in the model, the parameter
            has several values and option or state is not given, or a number is not valid
    """
    value_sets = get_value_sets(element, parameter, option, state)
    if not value_sets:
        return None
    label = f"{label_of(element)}.{parameter}"
    found, value_set = single_value_set(value_sets, label)
    return to_python(found, value_set.Published if published else value_set.ActualValue, label)


def rollUp(
    iteration: Iteration, parameter: str, option: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Adds up a parameter over the product tree, for example for a mass budget.

    Only the lowest elements count, so the total of an element is the sum of its parts and its own
    value is not used. Check "Missing" to see if the total is complete.

    Args:
        iteration: The Iteration to use
        parameter: The name or short name of the parameter type, which must be a number
        option: The name or short name of the option. Default: the first option

    Returns:
        A row for each element with Path, Name, Level, Total, Unit and Missing: the number of lowest
        elements without a value

    Raises:
        InvalidParametersException: If the parameter type or option does not exist, a value is not
            a number, or the values have different units
    """
    tree = getProductTree(iteration, option)
    paths = [tree_path(element) for element in tree]
    parents = {path[:-1] for path in paths if path}
    lowest = [element for element, path in zip(tree, paths) if path not in parents]
    get_used_parameter_types(iteration, lowest, parameter)  # raises if there is more than one
    totals = {path: [0.0, 0] for path in paths}
    units: Dict[Optional[str], str] = {}

    for element, path in zip(tree, paths):
        if path in parents:
            continue
        label = f"{label_of(element)}.{parameter}"
        value = getValue(element, parameter)
        if value is not None:
            if not isinstance(value, float):
                raise InvalidParametersException(f"{label}: '{value}' is not a number")
            scale = get_parameters(element, parameter)[0].Scale
            units.setdefault(scale.ShortName if scale is not None else None, label)
        for length in range(len(path) + 1):
            total = totals[path[:length]]
            total[0] += value or 0.0
            total[1] += value is None

    if len(units) > 1:
        examples = ", ".join(f"{unit} ({label})" for unit, label in units.items())
        raise InvalidParametersException(
            f"The values cannot be added up, because they have different units: {examples}"
        )
    return [
        {
            "Path": element.ShortName,
            "Name": element.Name,
            "Level": len(path),
            "Total": totals[path][0],
            "Unit": next(iter(units), None),
            "Missing": totals[path][1],
        }
        for element, path in zip(tree, paths)
    ]


def first_line(error: str) -> str:
    """Returns the message of a .NET error, without the stack trace."""
    return error.splitlines()[0].split(" ---> ")[-1] if error else "unknown error"


def kind_of(thing: Any) -> str:
    """Returns the class of a .NET object as text, for example "ElementUsage"."""
    return thing.ClassKind.ToString()


def short_names(things: Any) -> str:
    """Returns the short names of a collection as one text."""
    return ", ".join(thing.ShortName for thing in things)


def _same_kind(name: str, part: str) -> str:
    """Returns a part of a name, which is still only a name or short name if the whole name was."""
    return SearchText(part, name.field) if isinstance(name, SearchText) else part


def _get_fields(name: str) -> Tuple[str, ...]:
    """Returns the properties to compare a name with."""
    return (name.field,) if isinstance(name, SearchText) else ("ShortName", "Name")


def _best_matches(things: Any, name: str) -> List[Any]:
    """
    Returns the things with this name or short name. An exact match goes before a match in another
    case.
    """
    things = list(things)
    wanted = str(name)
    fields = _get_fields(name)
    matches = [t for t in things if any(getattr(t, field) == wanted for field in fields)]
    return matches or [
        t for t in things if any(getattr(t, f).lower() == wanted.lower() for f in fields)
    ]


def find_thing(things: Any, name: str, description: str) -> Any:
    """
    Finds a thing by name or short name. It never chooses between two things, except that something
    that is not deprecated goes first.

    Raises:
        InvalidParametersException: If there is no match, or more than one
    """
    things = list(things)
    matches = _best_matches(things, name)
    current = [match for match in matches if not getattr(match, "IsDeprecated", False)]
    matches = current or matches
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise _get_double_error(matches, name, description)

    names = sorted({getattr(thing, field) for thing in things for field in _get_fields(name)})
    hint = f"Available: {', '.join(names)}"
    if len(names) > 20:
        close = difflib.get_close_matches(str(name), names)
        hint = f"Did you mean: {', '.join(close)}?" if close else ""
    raise InvalidParametersException(f"There is no {description} '{name}'. {hint}".strip())


def _get_double_error(things: List[Any], name: str, description: str) -> InvalidParametersException:
    """Returns the exception for a name that fits more than one thing."""
    names = [(thing.ShortName, thing.Name) for thing in things]
    found = ", ".join(f"{short_name} ({full_name})" for short_name, full_name in names)
    advice = "They have the same name and short name, so rename one in COMET"
    if len(set(names)) > 1:
        advice = "Say which one you mean with byShortName('...') or byName('...')"
    return InvalidParametersException(
        f"There is more than one {description} '{name}': {found}. {advice}"
    )


def get_model_setup(thing: Any) -> EngineeringModelSetup:
    """Returns the EngineeringModelSetup of the model that contains a thing."""
    while kind_of(thing) != "EngineeringModel":
        thing = thing.Container
    return thing.EngineeringModelSetup


def get_reference_data(thing: Any, collection: str) -> Iterator[Any]:
    """Yields the things in a collection of all reference data libraries of a model."""
    for library in get_model_setup(thing).RequiredRdl:
        while library is not None:
            yield from getattr(library, collection)
            library = library.RequiredRdl


def tree_path(element: NestedElement) -> tuple:
    """
    Returns the usages from the top element to a nested element. It includes the Iid, because two
    usages can have the same short name.
    """
    return tuple((usage.ShortName, usage.Iid.ToString()) for usage in element.ElementUsage)


def label_of(element: Any) -> str:
    """Returns the text to show for an element, for example "Sat.Bat" for a usage."""
    if kind_of(element) == "ElementUsage":
        return f"{element.Container.ShortName}.{element.ShortName}"
    return element.ShortName


def get_parameter_type_ids(thing: Any, name: str) -> Set[str]:
    """
    Returns the Iids of the parameter types with a name. It searches all types of the model, and not
    only those of one element, because "m" and "M" can be different parameter types.

    Raises:
        InvalidParametersException: If there is no such parameter type
    """
    key = (get_model_setup(thing).Iid.ToString(), name)
    if key not in _parameter_type_ids:
        types = list(get_reference_data(thing, "ParameterType"))
        matches = _best_matches(types, name) or [find_thing(types, name, "parameter type")]
        _parameter_type_ids[key] = {match.Iid.ToString() for match in matches}
    return _parameter_type_ids[key]


def get_parameters(element: Any, name: str) -> List[Any]:
    """
    Returns the parameters of an element with this type. For a usage this is its override, or else
    the parameter of its element definition.

    Raises:
        InvalidParametersException: If the parameter type does not exist, or the element has more
            than one with this name
    """
    kind = kind_of(element)
    if kind == "NestedElement":
        parameters = [p.AssociatedParameter for p in element.NestedParameter]
    elif kind == "ElementUsage":
        parameters = list(element.ParameterOverride)
    else:
        parameters = list(element.Parameter)

    iids = get_parameter_type_ids(element, name)
    found = {
        p.ParameterType.Iid.ToString(): p.ParameterType
        for p in parameters
        if p.ParameterType.Iid.ToString() in iids
    }
    if len(found) > 1:
        found = {find_thing(found.values(), name, "parameter").Iid.ToString(): None}
    if not found and kind == "ElementUsage":
        return get_parameters(element.ElementDefinition, name)
    return [p for p in parameters if p.ParameterType.Iid.ToString() in found]


def get_used_parameter_types(iteration: Iteration, elements: List[Any], name: str) -> Set[str]:
    """
    Returns the Iid of the parameter type with this name that the elements use, or nothing if they
    do not have it.

    Raises:
        InvalidParametersException: If the parameter type does not exist, or the elements use
            different parameter types with this name, which cannot be compared or added up
    """
    get_parameter_type_ids(iteration, name)  # raises if it does not exist
    types = {
        parameter.ParameterType.Iid.ToString(): parameter.ParameterType
        for element in elements
        for parameter in get_parameters(element, name)
    }
    if len(types) > 1:
        raise _get_double_error(list(types.values()), name, "parameter type")
    return set(types)


def get_value_sets(
    element: Any, name: str, option: Optional[str], state: Optional[str]
) -> List[Tuple[Any, Any]]:
    """
    Returns the (parameter, value set) pairs of an element for a parameter, option and state.

    Raises:
        InvalidParametersException: If the parameter type, option or state does not exist, or the
            parameter does not depend on the option or state
    """
    parameters = get_parameters(element, name)
    if kind_of(element) == "NestedElement":
        # One value set can be behind several nested parameters: one for each component
        iids = {p.ParameterType.Iid.ToString() for p in parameters}
        unique = {}
        for nested in element.NestedParameter:
            if nested.AssociatedParameter.ParameterType.Iid.ToString() in iids:
                # pythonnet gives the interface IValueSet, which hides most properties
                value_set = getattr(nested.ValueSet, "__implementation__", nested.ValueSet)
                unique[value_set.Iid.ToString()] = (nested.AssociatedParameter, value_set)
        pairs = list(unique.values())
    else:
        pairs = [(p, value_set) for p in parameters for value_set in p.ValueSet]

    for wanted, field in ((option, "ActualOption"), (state, "ActualState")):
        available = {
            getattr(v, field).Iid.ToString(): getattr(v, field)
            for _, v in pairs
            if getattr(v, field) is not None
        }
        if wanted is not None and pairs:
            description = "option" if field == "ActualOption" else "state"
            if not available:
                raise InvalidParametersException(
                    f"{label_of(element)}.{name}: this does not have a value for each "
                    f"{description}, so do not give '{wanted}'"
                )
            found = find_thing(available.values(), wanted, description)
            pairs = [(p, v) for p, v in pairs if getattr(v, field).Iid == found.Iid]
    return pairs


def single_value_set(value_sets: List[Tuple[Any, Any]], label: str) -> Tuple[Any, Any]:
    """
    Returns the only (parameter, value set) pair.

    Raises:
        InvalidParametersException: If there are more
    """
    if len(value_sets) > 1:
        choices = [
            short_names(x for x in (v.ActualOption, v.ActualState) if x is not None)
            for _, v in value_sets
        ]
        raise InvalidParametersException(
            f"{label}: this has a value for each option or state. Give the option and state. "
            f"Available: {'; '.join(choices)}"
        )
    return value_sets[0]


def _get_components(parameter: Any, count: int) -> List[Tuple[Any, Any]]:
    """Returns the (parameter type, scale) of each value of a parameter."""
    parameter_type = parameter.ParameterType
    if kind_of(parameter_type) in _COMPOUND_KINDS:
        return [(c.ParameterType, c.Scale) for c in parameter_type.Component]
    return [(parameter_type, parameter.Scale)] * count


def _parse_number(text: str) -> Optional[float]:
    """Returns the number, or None if the text is not a number that COMET can store."""
    number = float(text) if _NUMBER.fullmatch(text) else math.inf
    return number if math.isfinite(number) else None


def to_python(parameter: Any, texts: Any, label: Optional[str] = None) -> Any:
    """
    Converts the values of a value set to Python values. With a label, a number or bool that is not
    valid raises an exception. Without a label, it stays text.
    """
    texts = list(texts)
    values: List[Any] = []
    for text, (parameter_type, _) in zip(texts, _get_components(parameter, len(texts))):
        kind = kind_of(parameter_type)
        value: Any = text
        if text in ("-", ""):
            value = None
        elif kind == "BooleanParameterType":
            value = {"true": True, "1": True, "false": False, "0": False}.get(text.lower())
        elif kind in _QUANTITY_KINDS:
            value = _parse_number(text)
        if value is None and text not in ("-", ""):
            if label is not None:
                expected = "a bool" if kind == "BooleanParameterType" else "a number"
                raise InvalidParametersException(f"{label}: '{text}' is not {expected}")
            value = text
        values.append(value)
    return simplify(values)


def simplify(values: List[Any]) -> Any:
    """Returns the value itself if there is only one, otherwise the list."""
    return values[0] if len(values) == 1 else values


def to_texts(parameter: Any, valueSet: Any, value: Any, label: str) -> List[str]:
    """
    Checks a new value and converts it to the text that COMET stores.

    Raises:
        InvalidParametersException: If the value is not correct
    """
    values = list(value) if isinstance(value, (list, tuple)) else [value]
    count = len(list(valueSet.Manual))
    if len(values) != count:
        raise InvalidParametersException(f"{label}: give {count} value(s), not {len(values)}")

    texts = []
    for item, (parameter_type, scale) in zip(values, _get_components(parameter, count)):
        text = str(item).lower() if isinstance(item, bool) else str(item).strip()
        if item is None or text == "":
            raise InvalidParametersException(f'{label}: the value is empty, use "-" to clear it')
        is_number = kind_of(parameter_type) in _QUANTITY_KINDS
        if is_number and text != "-" and _parse_number(text) is None:
            raise InvalidParametersException(
                f"{label}: '{text}' is not a number. Use a point for decimals, such as 21.7"
            )
        problem = ParameterValueValidator.Validate(text, parameter_type, scale)
        if problem is not None:
            raise InvalidParametersException(f"{label}: '{text}' is not valid. {problem}")
        texts.append(text)
    return texts
