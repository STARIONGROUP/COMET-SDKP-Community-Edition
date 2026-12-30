"""A fake model for the unit tests of comet_sdkp.Comet"""

from tests.unit.comet.fake_thing import Thing, make, make_value_set


class Model:
    """A satellite with two batteries, which share one element definition"""

    def __init__(self):
        self.owner = make("DomainOfExpertise", "SYS")
        self.power = make("DomainOfExpertise", "PWR")
        self.kg = make("RatioScale", "kg")
        self.mass = make("SimpleQuantityKind", "m", Name="mass")
        self.length = make("SimpleQuantityKind", "l", Name="length")
        self.gram = make("RatioScale", "g")
        self.shape = make("EnumerationParameterType", "shape")
        self.flag = make("BooleanParameterType", "flag")
        self.torque = make("SimpleQuantityKind", "M", Name="torque")
        self.status = make("TextParameterType", "status")
        component = Thing(ParameterType=self.length, Scale=None)
        self.position = make("CompoundParameterType", "pos", Component=[component, component])
        self.equipment = make("Category", "EQT")
        self.library = Thing(
            ParameterType=[
                self.mass,
                self.length,
                self.shape,
                self.flag,
                self.torque,
                self.status,
                self.position,
            ],
            DefinedCategory=[self.equipment],
            RequiredRdl=None,
        )
        self.setup = make(
            "EngineeringModelSetup",
            "Sat1",
            RequiredRdl=[self.library],
            ActiveDomain=[self.owner, self.power],
        )
        self.model = make("EngineeringModel", "", EngineeringModelSetup=self.setup)
        self.option = make("Option", "A")
        self.iteration = make(
            "Iteration",
            "",
            Container=self.model,
            Option=[self.option],
            Element=[],
            RequirementsSpecification=[],
            IterationSetup=Thing(FrozenOn=None),
        )
        self.option.Container = self.iteration

        self.bat = self.add_element("Bat", self.power, m="20.5")
        self.sat = self.add_element("Sat", self.owner, m="100")
        self.bat1 = self.add_usage(self.sat, "Bat1", self.bat)
        self.bat2 = self.add_usage(self.sat, "Bat2", self.bat)
        self.iteration.TopElement = self.sat

    def add_element(self, name, owner, **values):
        """Add an element definition with parameters"""
        element = make(
            "ElementDefinition",
            name,
            Owner=owner,
            Parameter=[],
            ContainedElement=[],
            Container=self.iteration,
        )
        for type_name, value in values.items():
            kind = {"m": self.mass, "l": self.length, "shape": self.shape}[type_name]
            self.add_parameter(element.Parameter, kind, owner, value)
        self.iteration.Element.append(element)
        return element

    def add_parameter(self, collection, parameter_type, owner, value, kind="Parameter"):
        """Add a parameter or override with one value set, or with the given value sets"""
        value_sets = value if isinstance(value, tuple) else [make_value_set(value)]
        parameter = make(
            kind,
            "",
            ParameterType=parameter_type,
            Owner=owner,
            Scale=self.kg,
            ValueSet=list(value_sets),
        )
        collection.append(parameter)
        return parameter

    def add_override(self, usage, parameter_type, value):
        """Give a usage its own value"""
        return self.add_parameter(
            usage.ParameterOverride, parameter_type, self.power, value, "ParameterOverride"
        )

    def add_usage(self, container, name, definition):
        """Add an element usage"""
        usage = make(
            "ElementUsage",
            name,
            ElementDefinition=definition,
            Container=container,
            Owner=definition.Owner,
            ParameterOverride=[],
            ExcludeOption=[],
        )
        container.ContainedElement.append(usage)
        return usage

    def nested(self, usages, definition):
        """Create a nested element, with the overrides of the usage"""
        overrides = usages[-1].ParameterOverride if usages else []
        overridden = {o.ParameterType for o in overrides}
        parameters = overrides + [
            p for p in definition.Parameter if p.ParameterType not in overridden
        ]
        return make(
            "NestedElement",
            ".".join(["Sat", *(u.ShortName for u in usages)]),
            Container=self.option,
            Owner=definition.Owner,
            ElementUsage=usages,
            NestedParameter=[
                Thing(AssociatedParameter=p, ValueSet=v) for p in parameters for v in p.ValueSet
            ],
        )

    def tree(self):
        """The nested elements in the order of the SDK: children before their parent"""
        return [
            self.nested([self.bat2], self.bat),
            self.nested([self.bat1], self.bat),
            self.nested([], self.sat),
        ]
