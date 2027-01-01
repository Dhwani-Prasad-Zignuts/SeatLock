from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

from app.shared.validators import DbId


RoleCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=32,
        pattern=r"^[a-z][a-z0-9_]*$",
    ),
]


RoleName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=64,
    ),
]


class RoleCreate(BaseModel):
    name: RoleName
    code: RoleCode
    description: str | None = Field(default=None, max_length=500)


class RoleUpdate(BaseModel):
    name: RoleName | None = None
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class RoleResponse(BaseModel):
    id: int
    organization_id: int | None
    name: str
    code: str
    description: str | None
    is_system: bool
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class RolePermissionUpdate(BaseModel):
    permission_ids: list[DbId] = Field(
        min_length=1,
        max_length=100,
    )


class PermissionResponse(BaseModel):
    id: int
    module_id: int
    name: str
    code: str
    description: str | None

    model_config = ConfigDict(from_attributes=True)


class RoleDetailResponse(RoleResponse):
    permissions: list[PermissionResponse]
