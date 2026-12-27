from pydantic import BaseModel, Field, model_validator


class JobRequirements(BaseModel):

    job_role: str | None = Field(
        description="Job role requested by the recruiter"
    )

    must_have: list[str] = Field(
        description="Mandatory technical skills"
    )

    nice_to_have: list[str] = Field(
        description="Optional or preferred technical skills"
    )

    minimum_experience: float = Field(
        ge=0,
        description="Minimum required years of experience"
    )

    maximum_experience: float | None = Field(
        ge=0,
        description="Maximum allowed years of experience, if specified"
    )

    search_keywords: list[str] = Field(
        description="Important technical keywords for BM25 search"
    )

    @model_validator(mode="after")
    def validate_experience(self):

        if (
            self.maximum_experience is not None
            and self.maximum_experience < self.minimum_experience
        ):
            raise ValueError(
                "Maximum experience cannot be less than minimum experience"
            )

        return self