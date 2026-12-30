"""
Mocks and fixtures for the unit tests of comet_sdkp.Comet

The .NET libraries are mocked. The fake model is built with Thing, which raises an error for a property
that does not exist, unlike MagicMock.
"""

import sys
from unittest.mock import MagicMock, patch

import pytest

from tests.unit.comet.fake_model import Model

# Before the import of comet_sdkp, which needs these modules
sys.modules["clr"] = MagicMock()
sys.modules["System"] = MagicMock()
sys.modules["System.Threading"] = MagicMock()
sys.modules["CDP4Common"] = MagicMock()
sys.modules["CDP4Common.Helpers"] = MagicMock()
sys.modules["CDP4Common.EngineeringModelData"] = MagicMock()
sys.modules["CDP4Common.SiteDirectoryData"] = MagicMock()
sys.modules["CDP4Common.Types"] = MagicMock()
sys.modules["CDP4Dal"] = MagicMock()
sys.modules["CDP4Dal.DAL"] = MagicMock()
sys.modules["CDP4Dal.Operations"] = MagicMock()
sys.modules["CDP4ServicesDal"] = MagicMock()

from comet_sdkp.Comet import Comet


@pytest.fixture
def model():
    """Provides a fake model, and a tree generator that returns its product tree"""
    fake = Model()
    with patch("comet_sdkp._model.NestedElementTreeGenerator") as generator:
        generator.return_value.GenerateNestedElements.side_effect = lambda *_: fake.tree()
        with patch("comet_sdkp._model.CategorizableThingExtensions") as categories:
            categories.GetAllCategories.side_effect = lambda element: element.Category
            with patch("comet_sdkp._model.ParameterValueValidator") as validator:
                validator.Validate.return_value = None
                fake.validator = validator
                yield fake


@pytest.fixture
def comet(model):
    """Provides an open session on the fake model"""
    service = Comet()
    service.isSessionOpen = True
    service.session = MagicMock()
    service.session.PermissionService.CanWrite.return_value = True
    transaction = MagicMock()
    with patch("comet_sdkp.Comet.prepareTransaction", return_value=(MagicMock(), transaction)):
        with patch("comet_sdkp.Comet.setValue") as set_value:
            service.write = MagicMock(return_value=None)
            service.transaction = transaction
            service.set_value = set_value
            yield service
