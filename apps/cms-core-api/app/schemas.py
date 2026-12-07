from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["admin", "editor", "lector"]
PostStatusType = Literal["BORRADOR", "PUBLICADO", "ARCHIVADO"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=3)


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    role: RoleType = "lector"


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: RoleType | None = None
    is_active: bool | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class PostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=500)
    content: str = Field(min_length=1)
    author: str = Field(min_length=1, max_length=255)
    category: str = Field(default="General", max_length=100)
    tags: str = Field(default="", max_length=500)
    cover_image: str | None = Field(default=None, max_length=500)
    status: PostStatusType | None = None
    is_published: bool | None = None


class PostUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    summary: str | None = Field(default=None, max_length=500)
    content: str | None = None
    author: str | None = Field(default=None, max_length=255)
    category: str | None = Field(default=None, max_length=100)
    tags: str | None = Field(default=None, max_length=500)
    cover_image: str | None = Field(default=None, max_length=500)
    status: PostStatusType | None = None
    is_published: bool | None = None


class PostResponse(BaseModel):
    id: int
    title: str
    slug: str
    summary: str | None
    content: str
    author: str
    category: str
    tags: str
    cover_image: str | None
    status: str
    is_published: bool
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class SectionCreate(BaseModel):
    key_name: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    subtitle: str | None = Field(default=None, max_length=255)
    content: str | None = None
    metadata_json: str | None = None
    order: int = 0
    is_active: bool = True


class SectionUpdate(BaseModel):
    key_name: str | None = Field(default=None, max_length=100)
    title: str | None = Field(default=None, max_length=255)
    subtitle: str | None = Field(default=None, max_length=255)
    content: str | None = None
    metadata_json: str | None = None
    order: int | None = None
    is_active: bool | None = None


class SectionResponse(BaseModel):
    id: int
    key_name: str
    title: str
    subtitle: str | None
    content: str | None
    metadata_json: str | None
    order: int
    is_active: bool
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
