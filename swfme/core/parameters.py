"""
Parameter System for sWFME

Type-safe input/output parameters for processes.
Inspired by the original sWFME C# implementation (2010).
"""

from typing import Any, Dict, List, Optional, Type, get_origin, get_args
from enum import Enum


class ParameterPhase(Enum):
    """Parameter lifecycle phase"""
    INIT = "init"  # During process initialization
    RUNTIME = "runtime"  # During process execution


#: Bekannte Formate fuer Text-Eingaben (#7384); nur Beschreibung, die Pruefung
#: macht der Aufrufer (etwa die Engine beim Ausloesen).
FORMATE = frozenset({"email"})


def _text_oder_none(wert: Any, feld: str, name: str) -> Optional[str]:
    """Reiner, nicht leerer Text oder None (#7384)."""
    if wert is None:
        return None
    if not isinstance(wert, str) or not wert.strip():
        raise ValueError(f"Parameter '{name}': {feld} muss ein nicht leerer Text sein")
    return wert


def _text_pflicht(wert: Any, feld: str, name: str) -> str:
    """Reiner, nicht leerer Text, ohne None (#7384, ReviewCodex 37139 H1)."""
    if wert is None:
        raise ValueError(f"Parameter '{name}': {feld} muss ein nicht leerer Text sein")
    return _text_oder_none(wert, feld, name)


def _auswahl_pruefen(auswahl: Any, name: str) -> Optional[List[Dict[str, str]]]:
    """`auswahl` als Liste von {wert, titel}, Werte eindeutig (#7384)."""
    if auswahl is None:
        return None
    if not isinstance(auswahl, list) or not auswahl:
        raise ValueError(f"Parameter '{name}': auswahl muss eine nicht leere Liste sein")
    gesehen = set()
    aus = []
    for eintrag in auswahl:
        if not isinstance(eintrag, dict) or set(eintrag) != {"wert", "titel"}:
            raise ValueError(f"Parameter '{name}': jeder Eintrag in auswahl braucht genau wert und titel")
        # Beide Felder sind Pflicht: None gilt hier nicht als "keine Angabe".
        wert = _text_pflicht(eintrag["wert"], "auswahl.wert", name)
        titel = _text_pflicht(eintrag["titel"], "auswahl.titel", name)
        if wert in gesehen:
            raise ValueError(f"Parameter '{name}': Wert '{wert}' steht zweimal in auswahl")
        gesehen.add(wert)
        aus.append({"wert": wert, "titel": titel})
    return aus


class Parameter:
    """
    Base class for process parameters with type safety.

    Features:
    - Type validation at assignment
    - Optional/Required distinction
    - Lifecycle phase tracking
    - Metadata support

    Example:
        >>> param = Parameter("user_id", int, required=True)
        >>> param.value = 123
        >>> param.value = "abc"  # Raises TypeError
    """

    def __init__(
        self,
        name: str,
        param_type: Type,
        required: bool = True,
        default: Any = None,
        description: str = "",
        titel: Optional[str] = None,
        hilfe: Optional[str] = None,
        auswahl: Optional[List[Dict[str, str]]] = None,
        format: Optional[str] = None,
    ):
        self.name = name
        self.param_type = param_type
        self.required = required
        self.description = description
        # #7384: Beschreibung fuer Formulare (Portal "Verwaltung"). Reiner
        # Text, nur Metadaten: Die Typpruefung unten aendert sich dadurch nicht.
        self.titel = _text_oder_none(titel, "titel", name)
        self.hilfe = _text_oder_none(hilfe, "hilfe", name)
        self.auswahl = _auswahl_pruefen(auswahl, name)
        if format is not None and format not in FORMATE:
            raise ValueError(f"Parameter '{name}': format muss eines von {sorted(FORMATE)} sein")
        self.format = format
        self._value: Optional[Any] = default
        self._locked = False
        self.phase = ParameterPhase.INIT

    @property
    def value(self) -> Any:
        """Get parameter value"""
        return self._value

    @value.setter
    def value(self, val: Any):
        """
        Set parameter value with type validation.

        Raises:
            TypeError: If value doesn't match declared type
            RuntimeError: If parameter is locked
        """
        if self._locked:
            raise RuntimeError(f"Parameter '{self.name}' is locked and cannot be modified")

        # Allow None for optional parameters
        if val is None and not self.required:
            self._value = None
            return

        # Type validation
        if not self._validate_type(val):
            raise TypeError(
                f"Parameter '{self.name}' expects type {self.param_type}, "
                f"got {type(val).__name__}"
            )

        self._value = val

    def _validate_type(self, val: Any) -> bool:
        """
        Validate value against declared type.
        Supports basic types, generics, and union types.
        """
        # Handle None
        if val is None:
            return not self.required

        # Simple type check
        if isinstance(self.param_type, type):
            return isinstance(val, self.param_type)

        # Handle generic types (List[int], Dict[str, Any], etc.)
        origin = get_origin(self.param_type)
        if origin is not None:
            # For now, just check the origin type (List, Dict, etc.)
            # Full generic validation would be more complex
            return isinstance(val, origin)

        # Fallback: accept anything for complex types
        return True

    def lock(self):
        """Lock parameter to prevent further modifications"""
        self._locked = True
        self.phase = ParameterPhase.RUNTIME

    def unlock(self):
        """Unlock parameter to allow modifications"""
        self._locked = False

    def is_set(self) -> bool:
        """Check if parameter has a value"""
        return self._value is not None

    def validate(self) -> bool:
        """
        Validate parameter state.

        Returns:
            True if parameter is valid

        Raises:
            ValueError: If required parameter is not set
        """
        if self.required and self._value is None:
            raise ValueError(f"Required parameter '{self.name}' is not set")
        return True

    def to_dict(self) -> dict:
        """Convert parameter to dictionary representation"""
        return {
            "name": self.name,
            "type": self.param_type.__name__ if isinstance(self.param_type, type) else str(self.param_type),
            "value": self._value,
            "required": self.required,
            "description": self.description,
            "phase": self.phase.value,
            "locked": self._locked,
            **self.beschreibung(),
        }

    def beschreibung(self) -> dict:
        """#7384: nur die gesetzten Formularfelder (titel, hilfe, auswahl)."""
        aus = {}
        if self.titel is not None:
            aus["titel"] = self.titel
        if self.hilfe is not None:
            aus["hilfe"] = self.hilfe
        if self.auswahl is not None:
            aus["auswahl"] = [dict(a) for a in self.auswahl]
        if self.format is not None:
            aus["format"] = self.format
        return aus

    def __repr__(self) -> str:
        return f"Parameter(name='{self.name}', type={self.param_type.__name__}, value={self._value})"


class InputParameter(Parameter):
    """
    Input parameter for a process.

    Input parameters are set before process execution and are
    typically locked during execution to prevent modification.

    Example:
        >>> input_param = InputParameter("filename", str, required=True)
        >>> input_param.value = "data.csv"
    """

    def __init__(
        self,
        name: str,
        param_type: Type,
        required: bool = True,
        default: Any = None,
        description: str = "",
        titel: Optional[str] = None,
        hilfe: Optional[str] = None,
        auswahl: Optional[List[Dict[str, str]]] = None,
        format: Optional[str] = None,
    ):
        super().__init__(name, param_type, required, default, description,
                         titel=titel, hilfe=hilfe, auswahl=auswahl, format=format)


class OutputParameter(Parameter):
    """
    Output parameter for a process.

    Output parameters are set during process execution and represent
    the results of the process.

    Example:
        >>> output_param = OutputParameter("result", int)
        >>> output_param.value = 42
    """

    def __init__(
        self,
        name: str,
        param_type: Type,
        required: bool = True,
        default: Any = None,
        description: str = ""
    ):
        super().__init__(name, param_type, required, default, description)


class ParameterSet:
    """
    Container for multiple parameters with dictionary-like access.

    Example:
        >>> params = ParameterSet()
        >>> params.add(InputParameter("user_id", int))
        >>> params["user_id"].value = 123
        >>> params.get("user_id")  # Returns Parameter object
    """

    def __init__(self):
        self._parameters: dict[str, Parameter] = {}

    def add(self, parameter: Parameter):
        """Add a parameter to the set"""
        self._parameters[parameter.name] = parameter

    def get(self, name: str) -> Optional[Parameter]:
        """Get parameter by name"""
        return self._parameters.get(name)

    def __getitem__(self, name: str) -> Parameter:
        """Dictionary-style access"""
        if name not in self._parameters:
            raise KeyError(f"Parameter '{name}' not found")
        return self._parameters[name]

    def __setitem__(self, name: str, parameter: Parameter):
        """Dictionary-style assignment"""
        self._parameters[name] = parameter

    def __contains__(self, name: str) -> bool:
        """Check if parameter exists"""
        return name in self._parameters

    def keys(self):
        """Get all parameter names"""
        return self._parameters.keys()

    def values(self):
        """Get all parameters"""
        return self._parameters.values()

    def items(self):
        """Get all parameter name-value pairs"""
        return self._parameters.items()

    def validate_all(self) -> bool:
        """
        Validate all parameters.

        Returns:
            True if all parameters are valid

        Raises:
            ValueError: If any required parameter is not set
        """
        for param in self._parameters.values():
            param.validate()
        return True

    def lock_all(self):
        """Lock all parameters"""
        for param in self._parameters.values():
            param.lock()

    def unlock_all(self):
        """Unlock all parameters"""
        for param in self._parameters.values():
            param.unlock()

    def to_dict(self) -> dict:
        """Convert all parameters to dictionary"""
        return {name: param.to_dict() for name, param in self._parameters.items()}

    def __repr__(self) -> str:
        return f"ParameterSet({len(self._parameters)} parameters)"
