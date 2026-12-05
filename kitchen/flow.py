from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import BaseModel, Field

import crew
import rules
import tracing as trace
from models import Recipe


class CookState(BaseModel):
    ingredients: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    servings: int = 2
    usable: list[str] = Field(default_factory=list)
    set_aside: list[str] = Field(default_factory=list)
    feedback: str = ""
    attempt: int = 0
    recipe: dict | None = None
    nutrition: dict | None = None
    rounds: list[dict] = Field(default_factory=list)
    best_score: int = 0
    outcome: str = ""
    reason: str = ""


class CookingFlow(Flow[CookState]):
    def __init__(self, on_progress=None, **kwargs):
        super().__init__(**kwargs)
        self._progress = on_progress or (lambda message: None)

    @start()
    def inspect_pantry(self):
        self._progress("The pantry inspector is checking your leftovers.")
        report = crew.inspect_pantry(self.state.ingredients)
        listed = set(self.state.ingredients)
        usable = [item.strip().lower() for item in report.usable if item.strip().lower() in listed]
        clashing = [item for item in usable if rules.unsafe(item, self.state.allergies)]
        self.state.usable = [item for item in usable if item not in clashing]
        self.state.set_aside = clashing + [item for item in self.state.ingredients if item not in usable]
        if self.state.set_aside:
            trace.event("kitchen", "items_set_aside", count=len(self.state.set_aside), allergy_clash=len(clashing))

    @router(inspect_pantry)
    def pantry_route(self, *args):
        if not self.state.usable:
            self.state.reason = "The inspector found nothing safe to cook with."
            return "refuse"
        return "start_cooking"

    @listen(or_("start_cooking", "redo"))
    def cook(self, *args):
        self.state.attempt += 1
        self._progress(f"The chef is cooking (attempt {self.state.attempt} of {rules.MAX_ATTEMPTS}).")
        recipe, nutrition = crew.cook(self.state.usable, self.state.allergies, self.state.servings, self.state.feedback)
        self.state.recipe = recipe.model_dump()
        self.state.nutrition = nutrition.model_dump()

    @router(cook)
    def check_and_judge(self, *args):
        recipe = Recipe.model_validate(self.state.recipe)
        clash = rules.unsafe([recipe.title, *recipe.ingredients, *recipe.steps], self.state.allergies)
        flagged = [a for a in self.state.nutrition.get("allergens", []) if str(a).lower() in self.state.allergies]
        if clash or flagged:
            self.state.reason = "The dish contains something you are allergic to: " + ", ".join(sorted(set(clash) | {str(a).lower() for a in flagged})) + "."
            self.state.rounds.append({"attempt": self.state.attempt, "score": None, "comment": "Stopped by the allergy check."})
            trace.event("kitchen", "allergy_check_failed", attempt=self.state.attempt, found=sorted(set(clash) | {str(a).lower() for a in flagged}), caught_by="code" if clash else "nutritionist")
            return "refuse"

        self._progress("The food critic is tasting the dish.")
        verdict = crew.judge(recipe)
        self.state.rounds.append({"attempt": self.state.attempt, "score": verdict.score, "comment": verdict.comment})
        self.state.best_score = max(self.state.best_score, verdict.score)
        trace.event("kitchen", "critic_scored", attempt=self.state.attempt, score=verdict.score, pass_score=rules.PASS_SCORE)
        if verdict.score >= rules.PASS_SCORE:
            return "serve"
        if self.state.attempt < rules.MAX_ATTEMPTS:
            self.state.feedback = verdict.improvement
            self._progress(f"The critic gave {verdict.score}/10. Back to the kitchen!")
            return "redo"
        self.state.reason = f"After {rules.MAX_ATTEMPTS - 1} redos the dish still scored below {rules.PASS_SCORE}/10."
        return "refuse"

    @listen("serve")
    def serve_dish(self, *args):
        self.state.outcome = "served"
        self._progress("Dish served!")

    @listen("refuse")
    def refuse_dish(self, *args):
        self.state.outcome = "refused"
        self._progress("The kitchen refused to serve this dish.")
