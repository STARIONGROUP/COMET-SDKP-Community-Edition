# Simple Methods

The module `comet_sdkp.Comet` has simple methods for the most common tasks. Start here if you are new to the SDK.

```python
from comet_sdkp.Comet import Comet, getProductTree, getValue

with Comet.connect("http://localhost:5000", "admin", "password") as comet:
    iteration = comet.openModel("LOFT")

    for element in getProductTree(iteration):
        print(element.ShortName, getValue(element, "mass"))

    comet.saveValue(iteration, "Bat", "mass", 21.7)
```

These rules are the same for all simple methods:

- **Errors are exceptions.** When something fails you get a `SessionException` or an `InvalidParametersException` with a
  message that helps, such as `There is no model 'LOFTT'. Available: LOFT`. Both are a `Cdp4Exception`.
- **An empty result means that there is no data**, not that something went wrong.
- **You can use the name or the short name**, such as `mass` or `m`, for models, domains, options, states, elements, usages,
  categories, parameter types and specifications. An exact match goes first, but another case also works. It never
  chooses for you, see [Names that fit more than one thing](#names-that-fit-more-than-one-thing).
- **Every method has two names**: `getValue` in the style of the COMET SDK, and `get_value` in the style of Python. They are
  the same, so use the one you like. This page uses the first style.

`Comet` extends `Cdp4SessionService`, so all methods in the [API reference](comet_sdkp.md) work as well. Be careful with
those: `write()` and some others return an error text or an empty list when they fail.

## Overview

| Method | What it does |
|---|---|
| `Comet.connect(url, user, password)` | Log in. With `with`, the session always closes |
| `comet.openModel(name)` | Open the active iteration of a model |
| `comet.saveValue(...)`, `comet.saveValues(...)` | Save one or more values |
| `getElement(iteration, name)` | Find one element |
| `getElements(iteration)` | Get all elements, or those of a category or owner |
| `getProductTree(iteration)` | Get the product tree, with the parts after their parent |
| `getValue(element, parameter)` | Get a value as a number, text or bool |
| `rollUp(iteration, parameter)` | Add up a parameter, for example for a mass budget |
| `getParameterTable(iteration)` and other tables | Get data as a table |
| `saveTable(rows, path)`, `readTable(path)` | Write and read Excel and CSV files |

## Open a model

```python
iteration = comet.openModel("LOFT")
iteration = comet.openModel("LOFT", domain="SYS")
iteration = comet.openModel("LOFT", iteration=1)
```

Without a domain, it uses the domain that is selected for you in COMET, or else your first domain. An older iteration is
frozen: you can read it, but not change it.

Opening a model that is already open gets the latest changes from the server.

## Names that fit more than one thing

A text can be the short name of one thing and the name of another, or two things can have the same name. Then you get an
exception with the things that were found, for example:

```
There is more than one parameter type 'x': x (position), pos_x (x). Say which one you mean with byShortName('...') or byName('...')
```

Use `byShortName` or `byName` in every place where you can give a name:

```python
getValue(battery, byShortName("m"))
getValue(battery, byName("mass"))
comet.saveValue(iteration, byShortName("Bat"), "mass", 21.7)
```

- A thing with the same name and short name is no problem, because it is still one thing.
- Something that is not deprecated goes before something that is deprecated.
- If two things have the same name and also the same short name, rename one in COMET.

## Read values

```python
battery = getElement(iteration, "Bat")
getValue(battery, "mass")                      # 21.6
getValue(battery, "mass", published=True)      # the published value
getValue(battery, "mass", state="Off")         # for a parameter with a value for each state
```

`getValue` returns:

- a number, text or bool, depending on the parameter type
- a list, for a parameter type with several components
- `None`, if the value is not set or the element does not have the parameter

A parameter type that does not exist in the model raises an exception, so a typing error is not hidden.

If you give an option or state for a parameter that does not depend on it, you get an exception.

Use a dot to find a usage: `getElement(iteration, "Sat.Bat")` is the usage `Bat` in the element `Sat`. Its value is the
override, if it has one, and otherwise the value of its element definition.

## Add up a parameter

```python
for row in rollUp(iteration, "mass"):
    print("    " * row["Level"], row["Name"], row["Total"], row["Unit"], row["Missing"])
```

Only the lowest elements count, so the total of an element is the sum of its parts. `Missing` is the number of lowest
elements without a value. If it is not 0, the total is not complete.

If the values have different units, such as kg and g, you get an exception instead of a wrong total.

## Save values

```python
comet.saveValue(iteration, "Bat", "mass", 21.7)

# Several values at once, which is much faster than one by one
comet.saveValues(iteration, {
    ("Bat", "mass"): 21.7,
    ("Sat", "length"): 2.5,
})
```

- **All or nothing.** If one value is not correct, nothing is saved, and the exception lists all problems.
- **Try it first.** With `check=True` it checks everything and returns the changes, but saves nothing.
- It returns a description of each change, such as `Bat.mass: 21.6 -> 21.7`.
- Use `"-"` to clear a value.
- It sets the manual value and makes that the actual value. Use `switch="COMPUTED"` or `"REFERENCE"` for the others.
- For a parameter with a value for each option or state, add them:
  `comet.saveValue(iteration, "Radio", "power", 5, state="On")`, or use the key `("Radio", "power", None, "On")`.

An element definition can be used several times. Changing `"Bat"` changes all its usages. `"Sat.Bat"` changes only that
usage, and needs an override for the parameter in COMET. The same is true for an element from `getProductTree`.

## Tables and Excel

A table is a list with a dict for each row:

```python
rows = getParameterTable(iteration, ["mass"])
print(rows[0]["Element"], rows[0]["Value"])
saveTable(rows, "masses.xlsx")
```

| Function | A row for each |
|---|---|
| `getParameterTable(iteration, parameters=None, missing=False)` | value, with its unit, owner and published value |
| `getElementTable(iteration)` | element definition |
| `getUsageTable(iteration)` | element usage |
| `getProductTreeTable(iteration, parameters)` | element in the product tree, with a column for each parameter |
| `getRequirementTable(iteration, specification=None)` | requirement |

Excel files need the package openpyxl: `pip install openpyxl`. CSV files work without it, but all values are text. In
Excel, save a CSV file as `CSV UTF-8`. For pandas, use
`pandas.DataFrame(rows)`.

### Change values in Excel

1. Save the table, and add a column `New value` in Excel:

   ```python
   saveTable(getParameterTable(iteration, ["mass"]), "masses.xlsx")
   ```

2. Fill in the new values, and save them in COMET:

   ```python
   changes = {
       (row["Element"], row["Parameter"], row["Option"], row["State"]): row["New value"]
       for row in readTable("masses.xlsx")
       if row["New value"] is not None
   }
   print(comet.saveValues(iteration, changes, check=True))
   ```

3. If the changes are correct, run it again without `check=True`.

## Not supported yet

- Creating elements, parameters and overrides
- Publishing values
- Files instead of a server
