from pydantic import BaseModel, Field, field_validator


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=300)
    options: list[str] = Field(min_length=4, max_length=4)
    correct: int = Field(ge=0, le=3)

    @field_validator("options")
    @classmethod
    def four_different_options(cls, options):
        if len({o.strip().lower() for o in options}) != 4 or any(not o.strip() for o in options):
            raise ValueError("options must be four different, non-empty answers")
        return options


class Answer(BaseModel):
    choice: int = Field(ge=0, le=3)
    reason: str = Field(max_length=300)


class HostLine(BaseModel):
    line: str = Field(max_length=300)


class FactCheck(BaseModel):
    ok: bool
    note: str = Field(max_length=300)
