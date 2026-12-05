from pydantic import BaseModel, Field


class PantryReport(BaseModel):
    usable: list[str]
    rejected: list[str] = Field(default_factory=list)


class Recipe(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    ingredients: list[str] = Field(min_length=1, max_length=30)
    steps: list[str] = Field(min_length=1, max_length=20)


class Nutrition(BaseModel):
    calories_per_serving: int = Field(ge=0, le=5000)
    tip: str
    allergens: list[str] = Field(default_factory=list)


class Verdict(BaseModel):
    score: int = Field(ge=1, le=10)
    comment: str
    improvement: str
