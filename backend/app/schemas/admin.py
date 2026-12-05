from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    role: Literal["analyst", "reviewer"]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().casefold()


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip()


class OrganizationMembershipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    organization_name: str = Field(min_length=2, max_length=160)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().casefold()

    @field_validator("organization_name")
    @classmethod
    def normalize_organization(cls, value: str) -> str:
        return value.strip()


class ReviewerAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_email: str = Field(min_length=3, max_length=255)

    @field_validator("reviewer_email")
    @classmethod
    def normalize_reviewer_email(cls, value: str) -> str:
        return value.strip().casefold()
