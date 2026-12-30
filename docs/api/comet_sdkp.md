# COMET SDKP API Reference

Complete API reference for the **COMET SDKP Community Edition**.

## Overview

The COMET SDKP library is implemented in `comet_sdkp/CDP4Adaptor.py` and exposes:

- **1 Main Class**: `Cdp4SessionService` - Session management and data operations
- **5 Utility Functions**: Product tree computation, element filtering, and transactions
- All other modules are internal implementation details

## Importing the SDK

```python
from comet_sdkp.CDP4Adaptor import (
    Cdp4SessionService,
    computeProductTree,
    getElementByParameterType,
    getElementByParameterTypeWhereAllValuesAreSet,
    prepareTransaction,
    setValue,
)
```

## Main Class

### Cdp4SessionService

The primary class for interacting with CDP4 servers.

**Location**: `comet_sdkp.CDP4Adaptor.Cdp4SessionService`

**Purpose**: Manages CDP4 server connections, model retrieval, and data operations.

#### Constructor

```python
service = Cdp4SessionService()
```

Creates a new session service instance. Initializes internal components:
- `session` - CDP4 session object
- `messageBus` - Message communication bus
- `dal` - Data access layer
- `isSessionOpen` - Connection status flag

#### Key Methods

##### `open(serverUri: str, userName: str, password: str, timeout_seconds: int = 30) -> str | None`

Connect to a CDP4 server.

**Parameters:**
- `serverUri` (str) - Server URL (e.g., `"http://localhost:5000"`)
- `userName` (str) - User account name
- `password` (str) - User password
- `timeout_seconds` (int) - Not used yet, see [issue 10](https://github.com/STARIONGROUP/COMET-SDKP-Community-Edition/issues/10)

**Returns:**
- `None` if successful
- Error message string if failed, for example when the server is unreachable or the password is wrong

**Raises:**
- `InvalidParametersException` if the URL, user name or password is empty
- `SessionException` if the session is already open

**Example:**
```python
service = Cdp4SessionService()
result = service.open("http://localhost:5000", "admin", "password")

if result is None:
    print("Connected successfully")
else:
    print(f"Connection failed: {result}")
```

##### `close() -> str | None`

Close the session. Always call this when you are done.

**Returns:**
- `None` if successful, or if no session was open
- Error message string if failed

**Example:**
```python
service.close()
```

##### `getParticipantModels() -> list`

Retrieve all models assigned to the current user.

**Returns:**
- List of engineering model objects
- An empty list if the session is not open or the call fails. The error is only logged

**Example:**
```python
if service.isSessionOpen:
    models = service.getParticipantModels()
    for model in models:
        print(f"Model: {model.Name} (ID: {model.Iid})")
```

##### `getAvailableDomains(setup: EngineeringModelSetup) -> list`

Get domains of expertise available for a model.

**Parameters:**
- `setup` (EngineeringModelSetup) - The model setup object

**Returns:**
- List of domain objects
- An empty list if the session is not open or the call fails. The error is only logged

**Raises:**
- `InvalidParametersException` if setup parameter is missing

**Example:**
```python
model = models[0]
domains = service.getAvailableDomains(model)

for domain in domains:
    print(f"Domain: {domain.Name}")
```

##### `openActiveIteration(setup: EngineeringModelSetup, domain: DomainOfExpertise) -> Iteration | str`

Open the active iteration for a model and domain.

**Parameters:**
- `setup` (EngineeringModelSetup) - The model setup
- `domain` (DomainOfExpertise) - The domain of expertise

**Returns:**
- Iteration object if successful
- Error message string if failed, or if the session is not open. Check this with `isinstance(iteration, str)`

**Raises:**
- `InvalidParametersException` if setup or domain not provided

**Example:**
```python
iteration = service.openActiveIteration(model, domains[0])

if isinstance(iteration, str):
    print(f"Failed to open iteration: {iteration}")
else:
    print(f"Opened iteration: {iteration.Iid}")
```

##### `write(transaction: ThingTransaction) -> None | str`

Write transaction changes to the server.

**Parameters:**
- `transaction` (ThingTransaction) - The transaction containing changes

**Returns:**
- `None` if successful
- Error message string if failed

**Raises:**
- `SessionException` if the session is not open
- `InvalidParametersException` if transaction not provided

**Note:**
Only objects that were added with `transaction.CreateOrUpdate()` are saved. See [setValue()](#setvalue).

**Example:**
```python
result = service.write(transaction)

if result is None:
    print("Changes written successfully")
else:
    print(f"Write failed: {result}")
```

#### Properties

##### `isSessionOpen: bool`

Current session connection status.

```python
if service.isSessionOpen:
    # Safe to use service methods
    models = service.getParticipantModels()
```

##### `session`

The underlying CDP4 session object. Provides access to low-level CDP4 functionality.

## Utility Functions

### computeProductTree()

Generate a nested element tree from an iteration.

**Signature:**
```python
def computeProductTree(iteration: Iteration, option: Option) -> list[NestedElement]
```

**Parameters:**
- `iteration` (Iteration) - The iteration containing elements
- `option` (Option) - The option for which to compute the tree

**Returns:**
- Flat list of NestedElement objects, in no fixed order. The `ShortName` contains the path, for example
  `Sat.Payload.Camera`. It is not always unique
- An empty list if the iteration has no top element or the call fails

**Raises:**  
- `InvalidParametersException` if iteration or option not provided

**Example:**
```python
from comet_sdkp.CDP4Adaptor import computeProductTree

tree = computeProductTree(iteration, option)
print(f"Product tree contains {len(tree)} elements")

for element in tree:
    print(f"  - {element.Name}")
```

### getElementByParameterType()

Filter elements that have a specific parameter type.

**Signature:**
```python
def getElementByParameterType(elements: list, parameterTypeName: str) -> list
```

**Parameters:**
- `elements` (list) - List of NestedElement objects to filter
- `parameterTypeName` (str) - Name of the parameter type to match (case-sensitive)

**Returns:**
- List of elements containing the specified parameter type

**Raises:**
- `InvalidParametersException` if the list of elements is `None` or empty, or the name is empty

**Example:**
```python
from comet_sdkp.CDP4Adaptor import getElementByParameterType

# Find all elements with "mass" parameter
if tree:
    mass_elements = getElementByParameterType(tree, "mass")
    print(f"Found {len(mass_elements)} elements with mass parameter")
```

### getElementByParameterTypeWhereAllValuesAreSet()

Filter elements where all values for a parameter type are set.

**Signature:**
```python
def getElementByParameterTypeWhereAllValuesAreSet(
    elements: list,
    parameterTypeName: str
) -> list
```

**Parameters:**
- `elements` (list) - List of elements to filter
- `parameterTypeName` (str) - Parameter type name (case-sensitive)

**Returns:**
- List of elements with all values set for the parameter

**Raises:**
- `InvalidParametersException` if the list of elements is `None` or empty, or the name is empty

**Note:**
Elements are excluded if any parameter value is "-" (unset).

**Example:**
```python
from comet_sdkp.CDP4Adaptor import getElementByParameterTypeWhereAllValuesAreSet

# Get elements where ALL mass values are provided
complete = getElementByParameterTypeWhereAllValuesAreSet(tree, "mass")
print(f"Elements with complete mass data: {len(complete)}")
```

### prepareTransaction()

Prepare an iteration for modification via a transaction.

**Signature:**
```python
def prepareTransaction(iteration: Iteration) -> tuple[Iteration, ThingTransaction]
```

**Parameters:**
- `iteration` (Iteration) - The iteration to prepare

**Returns:**
- Tuple of (cloned iteration, ThingTransaction)

**Raises:**
- `InvalidParametersException` if iteration not provided

**Example:**
```python
from comet_sdkp.CDP4Adaptor import prepareTransaction

cloned_iteration, transaction = prepareTransaction(iteration)

# Change a copy of each object and add it with transaction.CreateOrUpdate(copy)
# Then write changes
service.write(transaction)
```

### setValue()

Set values for a parameter value set.

**Signature:**
```python
def setValue(
    valueSet: ParameterValueSetBase,
    switchKind: ParameterSwitchKind,
    newValues: list[str]
) -> ParameterValueSetBase
```

**Parameters:**
- `valueSet` (ParameterValueSetBase) - The value set to modify
- `switchKind` (ParameterSwitchKind) - Which of the three values to set. It also becomes the actual value:
  - `MANUAL` - A value typed in by the owner
  - `COMPUTED` - A value calculated by the owner, for example by your script
  - `REFERENCE` - A value from another source, to compare with
- `newValues` (list[str]) - List of string values to set. Numbers must be converted with `str()`

**Returns:**
- The modified value set object

**Raises:**
- `InvalidParametersException` if the value set is missing, or the values are not a list of strings
- `ValueError` if the switch kind is not recognized

**Note:**
`setValue()` only changes the object in memory. Change a copy, and add that copy to the transaction with
`CreateOrUpdate()`. Without this, `write()` returns `None` (success) but the new value is not saved.

**Example:**
```python
from comet_sdkp.CDP4Adaptor import setValue
from CDP4Common.EngineeringModelData import ParameterSwitchKind

# param is a NestedParameter from the product tree, which has a single value set.
# __implementation__ gives the actual .NET object, which is needed to copy it.
value_set = param.ValueSet.__implementation__.Clone(False)

# The list has one value for each component, so a parameter such as mass has one value
setValue(value_set, ParameterSwitchKind.MANUAL, ["100"])
transaction.CreateOrUpdate(value_set)
```

A `Parameter` of an element definition has a list of value sets. Use `parameter.ValueSet[0].Clone(False)` there.

## Complete Example

Here's a complete example using the API. It overwrites the mass of every element it finds, so try it on a
test model:

```python
from comet_sdkp.CDP4Adaptor import (
    Cdp4SessionService,
    computeProductTree,
    getElementByParameterType,
    prepareTransaction,
    setValue,
)
from CDP4Common.EngineeringModelData import ParameterSwitchKind

# Initialize service
service = Cdp4SessionService()

# Connect to server
result = service.open("http://localhost:5000", "admin", "password")
if result is not None:
    print("✗ Connection failed")
    exit(1)

# Get models
models = service.getParticipantModels()
print(f"✓ Found {len(models)} models")

if not models:
    exit(0)

model = models[0]

# Get domains
domains = service.getAvailableDomains(model)
print(f"✓ Found {len(domains)} domains")

if not domains:
    exit(0)

# Open iteration
iteration = service.openActiveIteration(model, domains[0])
if isinstance(iteration, str):
    print(f"✗ Failed to open iteration: {iteration}")
    exit(1)

print(f"✓ Opened iteration: {iteration.Iid}")

# Compute product tree
if iteration.Option:
    option = iteration.Option[0]
    tree = computeProductTree(iteration, option)
    print(f"✓ Product tree has {len(tree)} elements")
    
    # Filter by parameter
    mass_elements = getElementByParameterType(tree, "mass")
    print(f"✓ Found {len(mass_elements)} elements with mass")
    
    # Prepare transaction for modifications
    cloned_iteration, transaction = prepareTransaction(iteration)
    
    # Modify values
    for element in mass_elements:
        for param in (element.NestedParameter or []):
            if param.AssociatedParameter.ParameterType.Name == "mass":
                # Change a copy and add it to the transaction, otherwise it is not saved
                value_set = param.ValueSet.__implementation__.Clone(False)
                setValue(value_set, ParameterSwitchKind.MANUAL, ["50.0"])
                transaction.CreateOrUpdate(value_set)
    
    # Write changes
    result = service.write(transaction)
    if result is None:
        print(f"✓ Successfully updated {len(mass_elements)} elements")
    else:
        print(f"✗ Write failed: {result}")

# Always close the session
service.close()
```

## Error Handling

Not every error is raised as an exception. When a call to the server or the .NET SDK fails:

| Function | On failure |
|---|---|
| `open()`, `close()`, `write()` | Return an error string. They return `None` on success |
| `openActiveIteration()` | Returns an error string instead of an iteration |
| `getParticipantModels()`, `getAvailableDomains()`, `computeProductTree()`, `getElementByParameterType()`, `getElementByParameterTypeWhereAllValuesAreSet()` | Return an empty list and log the error |
| `prepareTransaction()`, `setValue()` | Raise an exception |

Missing or invalid arguments raise an `InvalidParametersException`.

```python
from comet_sdkp.CDP4Adaptor import Cdp4SessionService, InvalidParametersException

service = Cdp4SessionService()

try:
    error = service.open("http://localhost:5000", "admin", "password")
except InvalidParametersException as e:
    print(f"Parameter error: {e}")
    exit(1)

if error is not None:
    print(f"Login failed: {error}")
    exit(1)

models = service.getParticipantModels()
service.close()
```

## See Also

- [Installation Guide](../guides/installation.md)
- [Getting Started Guide](../guides/getting_started.md)
- [Examples](../guides/examples.md)
- [Troubleshooting](../guides/troubleshooting.md)
