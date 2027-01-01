from typing import Annotated

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)


class RegisterRequest(BaseModel):

    # Spaces are stripped before the length is checked.
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=2,
            max_length=128,
        ),
    ]

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class LoginRequest(BaseModel):

    email: EmailStr

    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class RefreshRequest(BaseModel):

    refresh_token: str = Field(
        min_length=32,
        max_length=256
    )


class LogoutRequest(BaseModel):

    refresh_token: str = Field(
        min_length=32,
        max_length=256
    )


class TokenResponse(BaseModel):

    access_token: str
    refresh_token: str

    token_type: str = "bearer"

    expires_in: int


class UserResponse(BaseModel):

    id: int
    name: str
    email: EmailStr
    is_active: bool

    model_config = {
        "from_attributes": True
    }
