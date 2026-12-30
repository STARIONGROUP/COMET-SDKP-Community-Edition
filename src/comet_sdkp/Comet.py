"""
Simple methods for the most common tasks with COMET models.

Everything in this module raises an exception when something fails. It never returns an error
string, and an empty list only means that there is no data.

Example:
    from comet_sdkp.Comet import Comet, getProductTree, getValue

    with Comet.connect("http://localhost:5000", "admin", "pass") as comet:
        iteration = comet.openModel("LOFT")
        for element in getProductTree(iteration):
            print(element.ShortName, getValue(element, "mass"))
        comet.saveValue(iteration, "Bat", "mass", 21.7)
"""

from typing import Any, Dict, List, Optional, Tuple

from comet_sdkp._model import (
    VALUE_FIELDS,
    find_thing,
    first_line,
    get_value_sets,
    getElement,
    getElements,
    getProductTree,
    getValue,
    kind_of,
    label_of,
    rollUp,
    single_value_set,
    to_texts,
)
from comet_sdkp._search_text import byName, byShortName
from comet_sdkp._tables import (
    getElementTable,
    getParameterTable,
    getProductTreeTable,
    getRequirementTable,
    getUsageTable,
    readTable,
    saveTable,
)
from comet_sdkp.CDP4Adaptor import (
    Cdp4Exception,
    Cdp4SessionService,
    InvalidParametersException,
    SessionException,
    prepareTransaction,
    setValue,
)

# The .NET namespaces can only be imported after comet_sdkp.CDP4Adaptor has loaded the libraries
# pylint: disable=wrong-import-order
from CDP4Common.EngineeringModelData import (  # isort: skip
    EngineeringModel,
    Iteration,
    ParameterSwitchKind,
)

__all__ = [
    "Cdp4Exception",
    "Comet",
    "InvalidParametersException",
    "SessionException",
    "byName",
    "byShortName",
    "by_name",
    "by_short_name",
    "getElement",
    "getElementTable",
    "getElements",
    "getParameterTable",
    "getProductTree",
    "getProductTreeTable",
    "getRequirementTable",
    "getUsageTable",
    "getValue",
    "get_element",
    "get_element_table",
    "get_elements",
    "get_parameter_table",
    "get_product_tree",
    "get_product_tree_table",
    "get_requirement_table",
    "get_usage_table",
    "get_value",
    "readTable",
    "read_table",
    "rollUp",
    "roll_up",
    "saveTable",
    "save_table",
]

# The same functions with Python style names. Use the style that you like
by_name = byName
by_short_name = byShortName
get_element = getElement
get_element_table = getElementTable
get_elements = getElements
get_parameter_table = getParameterTable
get_product_tree = getProductTree
get_product_tree_table = getProductTreeTable
get_requirement_table = getRequirementTable
get_usage_table = getUsageTable
get_value = getValue
read_table = readTable
roll_up = rollUp
save_table = saveTable


class Comet(Cdp4SessionService):
    """
    A session with a CDP4-COMET server that is easy to use. It also has all methods of
    Cdp4SessionService, but some of those return an error string or an empty list on failure.

    Every method also has a Python style name, such as open_model for openModel.
    """

    @classmethod
    def connect(cls, url: str, user: str, password: str) -> "Comet":
        """
        Logs in and returns the open session. Use it with ``with``, so the session always closes.

        Args:
            url: The address of the CDP4-COMET server (e.g., http://localhost:5000)
            user: The user name
            password: The password

        Returns:
            The service with an open session

        Raises:
            SessionException: If the login fails
            InvalidParametersException: If required parameters are missing or invalid
        """
        service = cls()
        error = service.open(url, user, password)
        if error is not None:
            raise SessionException(f"Login to {url} failed: {first_line(error)}")
        return service

    def __enter__(self) -> "Comet":
        """Returns the service itself, for use in a ``with`` statement."""
        return self

    def __exit__(self, errorType: Any, *_: Any) -> None:
        """
        Closes the session at the end of a ``with`` statement.

        Raises:
            SessionException: If closing fails, unless there already is another exception
        """
        error = self.close()
        if error is not None and errorType is None:
            raise SessionException(f"Closing the session failed: {first_line(error)}")

    def openModel(
        self, name: str, domain: Optional[str] = None, iteration: Optional[int] = None
    ) -> Iteration:
        """
        Opens an iteration of a model. If it is already open, it gets the latest changes from the
        server.

        Args:
            name: The name or short name of the model
            domain: The name or short name of the domain of expertise. Default: the domain that is
                selected for the user in COMET, otherwise the first domain of the user
            iteration: The number of the iteration. Default: the active iteration

        Returns:
            The opened Iteration

        Raises:
            SessionException: If the session is not open or the iteration cannot be read
            InvalidParametersException: If the model, domain or iteration does not exist
        """
        if not self.isSessionOpen or self.session is None:
            raise SessionException("Session is not open")

        participants = self._get_participants()
        setup = find_thing(participants, name, "model")
        participant = participants[setup]
        domains = list(participant.Domain)

        if domain is not None:
            selected = find_thing(domains, domain, "domain")
        elif participant.SelectedDomain in domains:
            selected = participant.SelectedDomain
        elif domains:
            selected = domains[0]
        else:
            raise InvalidParametersException(f"You have no domain of expertise in '{name}'")

        numbers = {i.IterationNumber: i for i in setup.IterationSetup}
        if iteration is None:
            iteration_setup = self._get_active_iteration_setup(setup)
        else:
            iteration_setup = numbers.get(iteration)
        if iteration_setup is None:
            wanted = "active iteration" if iteration is None else f"iteration {iteration}"
            raise InvalidParametersException(
                f"Model '{name}' has no {wanted}. Available: {', '.join(map(str, sorted(numbers)))}"
            )

        iid = iteration_setup.IterationIid
        try:
            if self._get_opened_iteration(iid) is not None:
                self.session.SwitchDomain(iid, selected)
                self.session.Refresh().GetAwaiter().GetResult()
            else:
                engineering_model = EngineeringModel()
                engineering_model.Iid = setup.EngineeringModelIid
                to_read = Iteration()
                to_read.Iid = iid
                engineering_model.Iteration.Add(to_read)
                self.session.Read(to_read, selected).GetAwaiter().GetResult()
        except Exception as e:
            raise SessionException(f"Could not open '{name}': {first_line(str(e))}") from e

        opened = self._get_opened_iteration(iid)
        if opened is None:
            raise SessionException(f"Could not open '{name}': the server returned no data")
        return opened

    def saveValue(
        self,
        iteration: Iteration,
        element: Any,
        parameter: str,
        value: Any,
        *,
        option: Optional[str] = None,
        state: Optional[str] = None,
        switch: str = "MANUAL",
        check: bool = False,
    ) -> List[str]:
        """
        Saves one value on the server. To save more values, use saveValues, which is much faster.

        Args:
            iteration: The Iteration from openModel
            element: The element, see saveValues
            parameter: The name or short name of the parameter type
            value: The new value, see saveValues
            option: The option, only needed if the parameter has a value per option
            state: The state, only needed if the parameter has a value per state
            switch: Which value to set, see saveValues
            check: True to check everything without saving

        Returns:
            A list with a description of the change. Empty if the value was already set

        Raises:
            SessionException: If the session is not open or the server refuses the change
            InvalidParametersException: If the element, parameter or value is not correct
        """
        changes = {(element, parameter, option, state): value}
        return self.saveValues(iteration, changes, switch=switch, check=check)

    def saveValues(
        self,
        iteration: Iteration,
        changes: Dict[tuple, Any],
        *,
        switch: str = "MANUAL",
        check: bool = False,
    ) -> List[str]:
        """
        Saves values on the server, all or nothing. If one value is not correct, nothing is saved
        and the exception lists all problems.

        Args:
            iteration: The Iteration from openModel
            changes: A dict of (element, parameter): value, or, for a parameter with a value per
                option or state, (element, parameter, option, state): value. The element is the
                short name of an element definition ("Bat") or of a usage that has its own value
                ("Sat.Bat"), or an element from getElement or getProductTree. The value is a number,
                text or bool, or a list for a parameter with several components. Use "-" to clear it
            switch: Which value to set: "MANUAL", "COMPUTED" or "REFERENCE". It also becomes
                the actual value
            check: True to check everything without saving

        Returns:
            A list with a description of every change. Values that were already set are left out

        Raises:
            SessionException: If the session is not open or the server refuses the changes
            InvalidParametersException: If an element, parameter or value is not correct
        """
        if not self.isSessionOpen or self.session is None:
            raise SessionException("Session is not open")
        if switch not in VALUE_FIELDS:
            raise InvalidParametersException(
                f"switch must be one of {', '.join(VALUE_FIELDS)}, not '{switch}'"
            )
        if iteration.IterationSetup.FrozenOn is not None:
            raise InvalidParametersException("The iteration is frozen, it cannot be changed")

        planned: Dict[str, tuple] = {}
        problems = []
        for key, value in changes.items():
            try:
                label, value_set, texts = self._plan_change(iteration, key, value)
                iid = value_set.Iid.ToString()
                if iid in planned and planned[iid][2] != texts:
                    raise InvalidParametersException(
                        f"{label}: this is the same value as {planned[iid][0]}, but you gave "
                        f"{', '.join(texts)} and {', '.join(planned[iid][2])}"
                    )
                planned[iid] = (label, value_set, texts)
            except InvalidParametersException as e:
                problems.append(str(e))
        if problems:
            raise InvalidParametersException("Nothing was saved:\n- " + "\n- ".join(problems))

        descriptions = []
        _, transaction = prepareTransaction(iteration)
        for label, value_set, texts in planned.values():
            current = list(getattr(value_set, VALUE_FIELDS[switch]))
            if current == texts and value_set.ValueSwitch.ToString() == switch:
                continue
            clone = value_set.Clone(False)
            setValue(clone, getattr(ParameterSwitchKind, switch), texts)
            transaction.CreateOrUpdate(clone)
            old = ", ".join(value_set.ActualValue)
            descriptions.append(f"{label}: {old} -> {', '.join(texts)}")

        if descriptions and not check:
            error = self.write(transaction)
            if error is not None:
                # The server can have saved the changes before the connection was lost
                raise SessionException(
                    f"Saving failed: {first_line(error)}. Check in COMET if the values were changed"
                )
        return descriptions

    def _get_participants(self) -> Dict[Any, Any]:
        """
        Returns the models of the user, with the Participant of the user in each model. Unlike
        getParticipantModels, it does not return an empty result on failure.

        Raises:
            SessionException: If the models cannot be read
        """
        try:
            me = self.session.ActivePerson.Iid
            return {
                model: participant
                for model in self.session.RetrieveSiteDirectory().Model
                for participant in model.Participant
                if participant.Person.Iid == me
            }
        except Exception as e:
            raise SessionException(f"Could not read the models: {first_line(str(e))}") from e

    def _plan_change(self, iteration: Iteration, key: tuple, value: Any) -> Tuple[str, Any, list]:
        """
        Finds the value set for one change of saveValues and checks the new value.

        Returns:
            Tuple of (description, value set, values as text)

        Raises:
            InvalidParametersException: If the change is not possible
        """
        if not isinstance(key, tuple) or len(key) not in (2, 3, 4):
            raise InvalidParametersException(
                f"{key!r} must be (element, parameter) or (element, parameter, option, state)"
            )
        element, name, option, state = (*key, None, None)[:4]
        if isinstance(element, str):
            element = getElement(iteration, element)

        label = f"{label_of(element)}.{name}"
        value_sets = get_value_sets(element, name, option, state)
        if not value_sets:
            raise InvalidParametersException(f"{label}: the element does not have this parameter")
        parameter, value_set = single_value_set(value_sets, label)

        usage = element if kind_of(element) == "ElementUsage" else None
        if kind_of(element) == "NestedElement":
            usage = next(reversed(list(element.ElementUsage)), None)
        # A subscription is a value of another domain on a parameter or override
        is_subscription = kind_of(parameter) == "ParameterSubscription"
        source = parameter.Container if is_subscription else parameter
        if usage is not None and kind_of(source) != "ParameterOverride":
            raise InvalidParametersException(
                f"{label}: this usage has no value of its own. Use "
                f"'{usage.ElementDefinition.ShortName}' to change the value of all its usages, or "
                f"add an override in COMET first"
            )
        if not self.session.PermissionService.CanWrite(value_set):
            raise InvalidParametersException(
                f"{label}: you are not allowed to change this, it is owned by "
                f"{parameter.Owner.ShortName}"
            )
        return label, value_set, to_texts(parameter, value_set, value, label)

    # The same methods with Python style names
    open_model = openModel
    save_value = saveValue
    save_values = saveValues
    get_participant_models = Cdp4SessionService.getParticipantModels
    get_available_domains = Cdp4SessionService.getAvailableDomains
    open_active_iteration = Cdp4SessionService.openActiveIteration
