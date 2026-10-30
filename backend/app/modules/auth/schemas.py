from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Password = Field(min_length=1, max_length=128)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Password
    name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Password
    remember: bool = False
    # cookie: refresh token in an httpOnly cookie (browser) · body: returned in JSON (desktop app)
    transport: Literal["cookie", "body"] = "cookie"


class RefreshIn(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=200)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Password


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str = Password
    new_password: str = Password


class ProfileIn(BaseModel):
    name: str = Field(max_length=120)


class UserCreateIn(BaseModel):
    email: EmailStr
    password: str = Password
    name: str = Field(default="", max_length=120)
    roles: list[str] = Field(default_factory=lambda: ["user"], max_length=20)


class UserUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    roles: list[str] | None = Field(default=None, max_length=20)


class SetPasswordIn(BaseModel):
    password: str = Password


class RoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    description: str = Field(default="", max_length=255)
    permissions: list[str] = Field(default_factory=list, max_length=200)
