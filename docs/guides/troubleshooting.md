# Troubleshooting Guide

## Connection Issues

### Error: "The remote name could not be resolved"

**Symptom:**
```
The remote name could not be resolved: 'localhost'
```

**Solution:**
1. Check the server URL is correct
2. Verify the server is running
3. Check your network connection
4. Try using the IP address instead of hostname: `http://127.0.0.1:5000`

### Error: "No connection could be made"

**Symptom:**
```
No connection could be made because the target machine actively refused it
```

**Solution:**
1. Verify the CDP4 server is running
2. Check the correct port number (default: 5000)
3. Ensure firewall is not blocking the connection
4. Check that the server has the correct URL scheme (http vs https)

### Error: "Unauthorized"

**Symptom:**
```
The data-source replied with code Unauthorized: Unauthorized
```

**Solution:**
1. Verify username and password are correct
2. Check username case sensitivity
3. Ensure the user account is active in CDP4
4. Check user permissions in CDP4

## Import Errors

### Error: "No module named 'clr'"

**Symptom:**
```
ModuleNotFoundError: No module named 'clr'
```

**Solution:**
```bash
# Reinstall pythonnet. The quotes are needed, because > has a special meaning in the shell
pip install --force-reinstall "pythonnet>=3.0.5"
```

### Error: "No module named 'CDP4Common'"

**Cause:** pythonnet uses .NET 6 or higher (.NET Core), but the bundled SDK needs .NET Framework 4.8 or Mono

**Solution:** See the [Installation Guide](installation.md#other-requirements)

### Error: "No module named 'comet_sdkp'"

**Symptom:**
```
ModuleNotFoundError: No module named 'comet_sdkp'
```

**Solution:**
```bash
# The package is not published on PyPI yet, so install it from the source code
cd COMET-SDKP-Community-Edition
pip install .
```

## Session Issues

### Error: "Session already open"

**Cause:** You're trying to open a session that's already open

**Solution:**
```python
# Close existing session first
if service.isSessionOpen:
    service.isSessionOpen = False
    service.session = None

# Then open new session
service.open(url, username, password)
```

### Error: "No models found"

**Cause:** 
- No models are assigned to your user account
- The CDP4 server has no models defined
- Permission issue
- The session is not open or the call failed. `getParticipantModels()` returns an empty list then as well

**Solution:**
1. Check in CDP4 that models exist
2. Verify your user has access to the models
3. Contact your CDP4 administrator
4. Check the log messages. Failed calls are written to the standard `logging` module

### Error: "No active iteration found for model"

**Cause:** All iterations of the model are frozen (read-only)

**Solution:** Create a new iteration in COMET. `openActiveIteration()` can only open the iteration that is not frozen

### Error: "'str' object has no attribute ..." after openActiveIteration()

**Cause:** The iteration could not be opened. The function then returns the error as a string, not an iteration

**Solution:**
```python
iteration = service.openActiveIteration(model, domain)
if isinstance(iteration, str):
    print(f"Failed to open iteration: {iteration}")
```

### Error: "nestedElements list cannot be None or empty"

**Cause:** The product tree is empty, for example because the iteration has no top element

**Solution:**
```python
tree = computeProductTree(iteration, option)
if tree:
    mass_elements = getElementByParameterType(tree, "mass")
```

### No elements found, but the parameter exists

**Cause:** The name of a parameter type is case-sensitive. `mass` and `Mass` are different names

### A changed value is not saved, but write() reports success

**Cause:** The changed value was not added to the transaction with `CreateOrUpdate()`

**Solution:** See [setValue()](../api/comet_sdkp.md#setvalue)

## Performance Issues

### Slow Product Tree Computation

**Solution:**
- Compute tree once and reuse it
- Filter elements early
- Process in batches

```python
# Good - filter first
tree = computeProductTree(iteration, option)
mass_elements = getElementByParameterType(tree, "mass")

# Bad - iterate all then filter
for element in tree:
    if has_mass_parameter(element):
        process(element)
```

### Memory Usage Too High

**Solution:**
- Clear unused variables
- Process data in chunks
- Close sessions when done

```python
# Release memory
del large_list
service.isSessionOpen = False
service.session = None
```

## Type Errors in Tests

### Error: "MagicMock value cannot be converted to CDP4Common..."

**Cause:** Using mock objects where CDP4 expects real types

**Solution:**
Use `pytest.skip()` for tests that require real objects:

```python
def test_real_iteration():
    try:
        iteration = service.openActiveIteration(model, domain)
    except TypeError:
        pytest.skip("Cannot test with mocks - requires real CDP4 objects")
```

## Common Patterns

### Checking Session State

```python
if service.isSessionOpen:
    # Safe to use service
    models = service.getParticipantModels()
else:
    print("Session is not open")
```

### Safe Resource Cleanup

```python
try:
    service.open(url, user, password)
    # Do work
finally:
    if service.isSessionOpen:
        service.isSessionOpen = False
        service.session = None
```

### Handling Multiple Errors

`open()` does not raise an exception when the login fails, it returns the error as a string:

```python
error = service.open(url, user, password)

if error is None:
    print("Connected")
elif "resolved" in error:
    print("Server not found")
elif "refused" in error:
    print("Server is not running")
elif "Unauthorized" in error:
    print("Invalid credentials")
else:
    print(f"Unknown error: {error}")
```

## Getting Help

If you can't find a solution:

1. **Check the FAQ** - [FAQ Guide](faq.md)
2. **Search GitHub Issues** - [GitHub Issues](https://github.com/STARIONGROUP/COMET-SDKP-Community-Edition/issues)
3. **Create a GitHub Issue** with:
   - Error message and full stack trace
   - Steps to reproduce
   - Your environment (Python version, OS, SDK version)
   - What you expected vs. what happened

4. **Check CDP4 Documentation** - [CDP4 Project](https://github.com/STARIONGROUP/CDP4-COMET)