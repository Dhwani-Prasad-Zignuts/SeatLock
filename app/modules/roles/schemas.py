from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
)

from app.core.rbac_catalog import (
    ASSIGNABLE_PERMISSION_CODES,
    PERMISSION_POLICY,
    PermissionScope,
)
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
        max_length=100,
        description=(
            "The complete new set of permissions. "
            "An empty list removes all permissions."
        ),
    )


class RolePermissionUpdateResponse(BaseModel):
    message: str
    role_id: int
    permission_ids: list[int]


class ModuleResponse(BaseModel):
    id: int
    name: str
    code: str
    description: str | None

    model_config = ConfigDict(from_attributes=True)


class PermissionResponse(BaseModel):
    id: int
    module_id: int
    name: str
    code: str
    description: str | None

    model_config = ConfigDict(from_attributes=True)


class CatalogPermissionResponse(PermissionResponse):

    @computed_field
    @property
    def scope(self) -> PermissionScope:
        policy = PERMISSION_POLICY.get(self.code)

        return policy.scope if policy else PermissionScope.GLOBAL

    @computed_field(
        description="Whether it can be added to custom organization roles."
    )
    @property
    def is_assignable(self) -> bool:
        return self.code in ASSIGNABLE_PERMISSION_CODES


class RoleDetailResponse(RoleResponse):
    permissions: list[PermissionResponse]


class RoleAssignmentRequest(BaseModel):
    role_id: DbId


class MemberRoleResponse(BaseModel):
    organization_id: int
    user_id: int
    role_id: int
    role_code: str
    role_name: str
    is_active: bool


class GlobalRoleAssignmentResponse(BaseModel):
    user_id: int
    role_id: int
    role_code: str
    role_name: str
    is_active: bool
    assigned_at: datetime
