"""Unit tests for openModel()"""

from unittest.mock import MagicMock

import pytest

from comet_sdkp.Comet import Comet, InvalidParametersException, SessionException
from tests.unit.comet.fake_thing import Thing, make


class TestOpenModel:
    """Tests for openModel()"""

    @pytest.fixture
    def service(self):
        """Provides a session with one model, that has a frozen and an active iteration"""
        service = Comet()
        service.isSessionOpen = True
        service.session = MagicMock()
        me = service.session.ActivePerson
        self.domains = [make("DomainOfExpertise", "PWR"), make("DomainOfExpertise", "SYS")]
        self.participant = Thing(Person=me, Domain=self.domains, SelectedDomain=self.domains[1])
        self.setups = [
            Thing(IterationNumber=1, FrozenOn="2026", IterationIid="it-1"),
            Thing(IterationNumber=2, FrozenOn=None, IterationIid="it-2"),
        ]
        setup = make("EngineeringModelSetup", "LOFT", EngineeringModelIid="model")
        setup.Participant, setup.IterationSetup = [self.participant], self.setups
        other = make("EngineeringModelSetup", "Other", Participant=[Thing(Person=MagicMock())])
        service.session.RetrieveSiteDirectory.return_value.Model = [other, setup]
        self.opened = []
        service.session.OpenIterations.Keys = self.opened

        def read(iteration, _):
            self.opened.append(Thing(Iid=iteration.Iid))
            return MagicMock()

        service.session.Read.side_effect = read
        return service

    def test_opens_active_iteration_with_selected_domain(self, service):
        """Test the defaults"""
        assert service.openModel("LOFT").Iid == "it-2"
        assert service.session.Read.call_args.args[1] is self.domains[1]

    def test_uses_first_domain_when_none_is_selected(self, service):
        """Test a user without a selected domain"""
        self.participant.SelectedDomain = None
        service.openModel("LOFT")
        assert service.session.Read.call_args.args[1] is self.domains[0]

    def test_opens_given_iteration_and_domain(self, service):
        """Test a specific iteration and domain"""
        assert service.openModel("The LOFT", "pwr", 1).Iid == "it-1"
        assert service.session.Read.call_args.args[1] is self.domains[0]

    def test_open_iteration_is_refreshed_and_not_read_again(self, service):
        """Test that opening twice reads once, gets the changes and always sets the domain"""
        first = service.openModel("LOFT", "PWR")
        service.session.Refresh.assert_not_called()
        assert service.openModel("LOFT") is first
        assert service.session.Read.call_count == 1
        service.session.SwitchDomain.assert_called_once_with("it-2", self.domains[1])
        service.session.Refresh.return_value.GetAwaiter().GetResult.assert_called_once_with()

    def test_failed_site_directory_raises(self, service):
        """Test that the real cause is shown, and not that the model does not exist"""
        service.session.RetrieveSiteDirectory.side_effect = Exception("connection lost")
        with pytest.raises(SessionException, match="Could not read the models: connection lost"):
            service.openModel("LOFT")

    @pytest.mark.parametrize(
        "arguments, message",
        [
            (("LOFTT",), "There is no model 'LOFTT'. Available: LOFT, The LOFT"),
            (("LOFT", "XYZ"), "There is no domain 'XYZ'"),
            (("LOFT", None, 7), "Model 'LOFT' has no iteration 7. Available: 1, 2"),
        ],
    )
    def test_unknown_name_raises_with_the_choices(self, service, arguments, message):
        """Test that the error helps the user"""
        with pytest.raises(InvalidParametersException) as exc_info:
            service.openModel(*arguments)
        assert message in str(exc_info.value)

    def test_no_active_iteration_raises(self, service):
        """Test a model with only frozen iterations"""
        self.setups[1].FrozenOn = "2026"
        with pytest.raises(InvalidParametersException, match="no active iteration"):
            service.openModel("LOFT")

    def test_no_domain_raises(self, service):
        """Test a user without a domain in the model"""
        self.participant.Domain, self.participant.SelectedDomain = [], None
        with pytest.raises(InvalidParametersException, match="no domain of expertise"):
            service.openModel("LOFT")

    def test_failed_read_raises(self, service):
        """Test that a .NET error becomes a SessionException"""
        service.session.Read.side_effect = Exception("server gone\n  at X")
        with pytest.raises(SessionException) as exc_info:
            service.openModel("LOFT")
        assert str(exc_info.value) == "Could not open 'LOFT': server gone"

    def test_cancelled_read_raises(self, service):
        """Test that a read without a result is not silent"""
        service.session.Read.side_effect = None
        with pytest.raises(SessionException, match="returned no data"):
            service.openModel("LOFT")

    def test_closed_session_raises(self):
        """Test without a login"""
        with pytest.raises(SessionException, match="not open"):
            Comet().openModel("LOFT")
