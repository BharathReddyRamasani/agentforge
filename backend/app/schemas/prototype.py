"""Agent output contract: Product/UX & Prototype Build Agent (AGENT 3)."""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ScreenField(BaseModel):
    name: str
    label: str
    type: Literal["text", "email", "password", "date", "select", "textarea", "number"] = "text"
    options: list[str] = []


class StatItem(BaseModel):
    label: str
    value: str


class ScreenSection(BaseModel):
    type: Literal[
        "hero",
        "stats",
        "cards",
        "list",
        "form",
        "detail",
        "chart",
        "ml_studio",
        "genai_rag",
        "computer_vision",
        "automation_dag",
        "api_console",
    ] = "cards"
    title: str = ""
    subtitle: str = ""
    items: list[str] = []
    fields: list[ScreenField] = []
    stats: list[StatItem] = []

    @model_validator(mode="after")
    def validate_interaction_structure(self):
        if self.type == "form" and not self.fields:
            raise ValueError("A form section requires labeled fields and supported input types")
        return self


class Screen(BaseModel):
    name: str
    title: str
    sections: list[ScreenSection] = []


class Theme(BaseModel):
    primary_color: str = "#4f46e5"
    accent_color: str = "#0ea5e9"
    background_color: str = "#f8fafc"


class PrototypeSpec(BaseModel):
    """Specification from which a runnable interactive HTML prototype is synthesized."""

    app_name: str = Field(min_length=1)
    tagline: str = ""
    theme: Theme = Theme()
    screens: list[Screen] = Field(min_length=2)
    navigation: list[str] = []
    user_flow: list[str] = []
    features: list[str] = []
    sample_data: dict = {}
    roles: list[str] = []

class JourneyStep(BaseModel):
    action: Literal["click", "fill", "select", "upload", "expect"]
    target: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")
    value: str = Field(default="", max_length=131072)
    choices: list[str] = Field(default_factory=list, max_length=40)
    filename: str = Field(default="", pattern=r"^(?:[A-Za-z0-9_-]+\.(?:csv|json|txt))?$")

    @model_validator(mode="after")
    def require_value(self):
        if self.choices:
            if self.action != "select" or self.value not in self.choices:
                raise ValueError("Supply choices only on select steps and include the selected label")
            if any(not v.strip() or v != v.strip() or len(v) > 160 for v in self.choices):
                raise ValueError("Use concise, non-empty choice labels")
        if self.action == "upload" and not self.filename:
            raise ValueError("A dataset upload needs a .csv, .json or .txt filename")
        if self.action in ("select", "expect") and not self.value.strip():
            raise ValueError("Supply a concrete input or expected visible text")
        return self


class LocalAction(BaseModel):
    """Optional bindings to the offline record list, using journey target names."""
    button: str
    operation: Literal["add", "search", "reset", "update", "delete", "sum", "average", "product", "minimum", "maximum", "range", "reserve", "cancel"]
    collection: str = Field(default="", max_length=64)
    unique_key: bool = False
    fields: list[str] = Field(default_factory=list, max_length=40)
    result: str


class PrototypeJourney(BaseModel):
    name: str = Field(min_length=1)
    criteria: list[int] = Field(min_length=1)
    steps: list[JourneyStep] = Field(min_length=2, max_length=30)
    start_path: str = Field(default="/", max_length=160, pattern=r"^/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*$")
    prerequisites: list[str] = Field(default_factory=list, max_length=12)
    session: Literal["authenticated", "anonymous"] = "authenticated"
    persists_record: bool = False
    after_reload: list[JourneyStep] = Field(default_factory=list, max_length=20)
    screen: str = ""
    local_actions: list[LocalAction] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def require_business_action(self):
        if self.steps[-1].action != "expect" or not any(s.action == "click" for s in self.steps[:-1]):
            raise ValueError("Exercise a user action and finish by checking its visible outcome")
        if self.persists_record and (not self.after_reload or self.after_reload[-1].action != "expect"):
            raise ValueError("A persisted change requires a verification journey after reload")
        return self


class JourneyDesign(BaseModel):
    journeys: list[PrototypeJourney] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def distinguish_inputs_from_outcomes(self):
        steps = [step for journey in self.journeys for step in [*journey.steps, *journey.after_reload]]
        inputs = {step.target for step in steps if step.action in {"fill", "upload", "select"}}
        outcomes = {step.target for step in steps if step.action == "expect"}
        if overlap := sorted(inputs & outcomes):
            raise ValueError(f"Use separate visible result elements for expect steps; these targets are input controls: {overlap}")
        kinds = {}
        for step in steps:
            if step.target.startswith("af-internal-"):
                raise ValueError("Use application targets only. Navigation IDs are reserved")
            if kinds.setdefault(step.target, step.action) != step.action:
                raise ValueError(f"Use distinct targets for different control types: {step.target}")
        bindings = {}
        for journey in self.journeys:
            for binding in journey.local_actions:
                if kinds.get(binding.button) != "click" or kinds.get(binding.result) != "expect":
                    raise ValueError("Local actions need a click button and a visible expect target")
                if not binding.fields and binding.operation not in ("search", "reset"):
                    raise ValueError("Supply input controls for this action")
                if any(kinds.get(k) not in ("fill", "select") or "password" in k.lower() for k in binding.fields):
                    raise ValueError("Bind only existing non-password fill/select controls")
                if binding.operation in ("reserve", "cancel"):
                    if len(binding.fields) != 1 or kinds.get(binding.fields[0]) != "select":
                        raise ValueError("Reservations need one time selector")
                    labels = {label for step in steps if step.target == binding.fields[0]
                              for label in [step.value, *step.choices]}
                    if len(labels) < 2:
                        raise ValueError("Provide at least two available reservation choices")
                if binding.operation == "update" and len(binding.fields) < 2:
                    raise ValueError("Update requires an existing key and replacement fields")
                if bindings.setdefault(binding.button, binding) != binding:
                    raise ValueError(f"Conflicting actions for {binding.button}")
        return self


class PrototypeSource(BaseModel):
    markup: str = Field(min_length=1)
    css: str = Field(min_length=1)
    javascript: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_embeddable_source(self):
        if re.search(r"</script\b", self.javascript, re.I) or re.search(r"</style\b", self.css, re.I):
            raise ValueError("Return raw JavaScript and CSS without closing script or style tags")
        return self


class WorkingPrototype(PrototypeSpec):
    screens: list[Screen] = Field(min_length=1)
    journeys: list[PrototypeJourney]
    acceptance_criteria: list[str]
    source: PrototypeSource
    interaction_contract: dict = Field(default_factory=dict)
    html_sha256: str = Field(default="", pattern=r"^(?:[a-f0-9]{64})?$")
