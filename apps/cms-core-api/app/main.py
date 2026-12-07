from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.idempotency import (
    compute_request_hash,
    lookup_idempotent_response,
    store_idempotent_response,
    validate_idempotency_key,
)
from app.seed import seed_database
from app.ssg_client import trigger_ssg_rebuild


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="SimpleCMS Core API",
    description="API RESTful de administración CMS con RBAC JWT, idempotencia y disparo SSG.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


def commit_or_raise_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflicto con una restricción de base de datos (por ejemplo, slug o clave duplicada).",
        ) from exc


def resolve_post_status(
    status_val: str | None,
    is_published_val: bool | None,
    fallback_status: str = "BORRADOR",
) -> tuple[str, bool]:
    if status_val is not None:
        normalized = status_val.upper()
        return normalized, normalized == "PUBLICADO"
    if is_published_val is not None:
        return ("PUBLICADO" if is_published_val else "BORRADOR"), bool(is_published_val)
    return fallback_status, fallback_status == "PUBLICADO"


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    dialect = engine.dialect.name
    return {
        "status": "ok",
        "service": "cms-core-api",
        "environment": settings.environment,
        "database": dialect,
    }


# ---------- Auth & Users ----------


@app.post("/api/v1/auth/login", response_model=schemas.TokenResponse, tags=["Auth"])
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(models.User).where(models.User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta deshabilitada.",
        )
    token = create_access_token(user)
    return schemas.TokenResponse(access_token=token, user=schemas.UserResponse.model_validate(user))


@app.get("/api/v1/auth/me", response_model=schemas.UserResponse, tags=["Auth"])
def me(current_user: models.User = Depends(get_current_user)):
    return current_user


@app.get("/api/v1/users", response_model=list[schemas.UserResponse], tags=["Users"])
def list_users(
    _: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return db.scalars(select(models.User).order_by(models.User.id)).all()


@app.post(
    "/api/v1/users",
    response_model=schemas.UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Users"],
)
def create_user(
    payload: schemas.UserCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    admin_user: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    validated_key = validate_idempotency_key(idempotency_key)
    req_hash = compute_request_hash("POST", request.url.path, payload.model_dump())
    if validated_key:
        cached = lookup_idempotent_response(
            db, validated_key, "POST", request.url.path, admin_user.id, req_hash
        )
        if cached is not None:
            return cached

    user = models.User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    commit_or_raise_conflict(db)
    db.refresh(user)

    serialized = schemas.UserResponse.model_validate(user).model_dump_json()
    if validated_key:
        store_idempotent_response(
            db,
            validated_key,
            "POST",
            request.url.path,
            admin_user.id,
            req_hash,
            status.HTTP_201_CREATED,
            serialized,
        )
    return JSONResponse(content=schemas.UserResponse.model_validate(user).model_dump(mode="json"), status_code=201)


@app.patch("/api/v1/users/{user_id}", response_model=schemas.UserResponse, tags=["Users"])
def update_user(
    user_id: int,
    payload: schemas.UserUpdate,
    _: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    commit_or_raise_conflict(db)
    db.refresh(user)
    return user


# ---------- Public endpoints for SSG & static readers ----------


@app.get("/api/v1/public/posts", response_model=list[schemas.PostResponse], tags=["Public"])
def list_public_posts(db: Session = Depends(get_db)):
    return db.scalars(
        select(models.Post)
        .where(models.Post.status == "PUBLICADO")
        .order_by(models.Post.created_at.desc())
    ).all()


@app.get("/api/v1/public/sections", response_model=list[schemas.SectionResponse], tags=["Public"])
def list_public_sections(db: Session = Depends(get_db)):
    return db.scalars(
        select(models.Section)
        .where(models.Section.is_active.is_(True))
        .order_by(models.Section.order, models.Section.id)
    ).all()


# ---------- Posts CRUD ----------


@app.post(
    "/api/v1/posts",
    response_model=schemas.PostResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Posts"],
)
def create_post(
    post: schemas.PostCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: models.User = Depends(require_roles("admin", "editor")),
    db: Session = Depends(get_db),
):
    validated_key = validate_idempotency_key(idempotency_key)
    req_hash = compute_request_hash("POST", request.url.path, post.model_dump())
    if validated_key:
        cached = lookup_idempotent_response(
            db, validated_key, "POST", request.url.path, current_user.id, req_hash
        )
        if cached is not None:
            return cached

    resolved_status, resolved_published = resolve_post_status(post.status, post.is_published)
    if current_user.role == "editor" and resolved_status != "BORRADOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un Editor solo puede crear publicaciones en estado BORRADOR.",
        )

    data = post.model_dump(exclude={"status", "is_published"})
    db_post = models.Post(
        **data,
        status=resolved_status,
        is_published=resolved_published,
        published_at=datetime.now(timezone.utc) if resolved_published else None,
    )
    db.add(db_post)
    commit_or_raise_conflict(db)
    db.refresh(db_post)

    if resolved_published:
        background_tasks.add_task(trigger_ssg_rebuild, "cms-core-api:post-created")

    response_model = schemas.PostResponse.model_validate(db_post)
    if validated_key:
        store_idempotent_response(
            db,
            validated_key,
            "POST",
            request.url.path,
            current_user.id,
            req_hash,
            status.HTTP_201_CREATED,
            response_model.model_dump_json(),
        )
    return JSONResponse(content=response_model.model_dump(mode="json"), status_code=201)


@app.get("/api/v1/posts", response_model=list[schemas.PostResponse], tags=["Posts"])
def list_posts(
    status_filter: str | None = None,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(models.Post).order_by(models.Post.created_at.desc())
    if current_user.role == "lector":
        stmt = stmt.where(models.Post.status == "PUBLICADO")
    elif status_filter:
        stmt = stmt.where(models.Post.status == status_filter.upper())
    return db.scalars(stmt).all()


@app.get("/api/v1/posts/{post_id}", response_model=schemas.PostResponse, tags=["Posts"])
def get_post(
    post_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = db.get(models.Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")
    if current_user.role == "lector" and post.status != "PUBLICADO":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado.")
    return post


@app.patch("/api/v1/posts/{post_id}", response_model=schemas.PostResponse, tags=["Posts"])
def update_post(
    post_id: int,
    post_update: schemas.PostUpdate,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: models.User = Depends(require_roles("admin", "editor")),
    db: Session = Depends(get_db),
):
    validated_key = validate_idempotency_key(idempotency_key)
    req_hash = compute_request_hash(
        "PATCH", request.url.path, post_update.model_dump(exclude_unset=True)
    )
    if validated_key:
        cached = lookup_idempotent_response(
            db, validated_key, "PATCH", request.url.path, current_user.id, req_hash
        )
        if cached is not None:
            return cached

    post = db.get(models.Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

    was_published = post.status == "PUBLICADO"
    updates = post_update.model_dump(exclude_unset=True)

    if "status" in updates or "is_published" in updates:
        new_status, new_published = resolve_post_status(
            updates.pop("status", None),
            updates.pop("is_published", None),
            fallback_status=post.status,
        )
        if current_user.role == "editor" and new_status != "BORRADOR":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo el Administrador puede publicar o archivar publicaciones.",
            )
        post.status = new_status
        post.is_published = new_published
        if new_published and post.published_at is None:
            post.published_at = datetime.now(timezone.utc)
    elif current_user.role == "editor" and post.status != "BORRADOR":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un Editor solo puede modificar publicaciones en estado BORRADOR.",
        )

    for field, value in updates.items():
        setattr(post, field, value)

    commit_or_raise_conflict(db)
    db.refresh(post)

    if was_published or post.status == "PUBLICADO":
        background_tasks.add_task(trigger_ssg_rebuild, "cms-core-api:post-updated")

    response_model = schemas.PostResponse.model_validate(post)
    if validated_key:
        store_idempotent_response(
            db,
            validated_key,
            "PATCH",
            request.url.path,
            current_user.id,
            req_hash,
            status.HTTP_200_OK,
            response_model.model_dump_json(),
        )
    return post


@app.delete("/api/v1/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Posts"])
def delete_post(
    post_id: int,
    current_user: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    post = db.get(models.Post, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

    if post.status in ("PUBLICADO", "ARCHIVADO"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se puede eliminar físicamente una publicación en estado {post.status}. "
                "Solo las publicaciones en estado BORRADOR pueden eliminarse físicamente."
            ),
        )

    db.delete(post)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Sections CRUD ----------


@app.post(
    "/api/v1/sections",
    response_model=schemas.SectionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Sections"],
)
def create_section(
    section: schemas.SectionCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    admin_user: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    validated_key = validate_idempotency_key(idempotency_key)
    req_hash = compute_request_hash("POST", request.url.path, section.model_dump())
    if validated_key:
        cached = lookup_idempotent_response(
            db, validated_key, "POST", request.url.path, admin_user.id, req_hash
        )
        if cached is not None:
            return cached

    db_section = models.Section(**section.model_dump())
    db.add(db_section)
    commit_or_raise_conflict(db)
    db.refresh(db_section)

    background_tasks.add_task(trigger_ssg_rebuild, "cms-core-api:section-created")

    response_model = schemas.SectionResponse.model_validate(db_section)
    if validated_key:
        store_idempotent_response(
            db,
            validated_key,
            "POST",
            request.url.path,
            admin_user.id,
            req_hash,
            status.HTTP_201_CREATED,
            response_model.model_dump_json(),
        )
    return JSONResponse(content=response_model.model_dump(mode="json"), status_code=201)


@app.get("/api/v1/sections", response_model=list[schemas.SectionResponse], tags=["Sections"])
def list_sections(
    _: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(models.Section).order_by(models.Section.order, models.Section.id)
    ).all()


@app.get("/api/v1/sections/{section_id}", response_model=schemas.SectionResponse, tags=["Sections"])
def get_section(
    section_id: int,
    _: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    section = db.get(models.Section, section_id)
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")
    return section


@app.patch("/api/v1/sections/{section_id}", response_model=schemas.SectionResponse, tags=["Sections"])
def update_section(
    section_id: int,
    section_update: schemas.SectionUpdate,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    admin_user: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    validated_key = validate_idempotency_key(idempotency_key)
    req_hash = compute_request_hash(
        "PATCH", request.url.path, section_update.model_dump(exclude_unset=True)
    )
    if validated_key:
        cached = lookup_idempotent_response(
            db, validated_key, "PATCH", request.url.path, admin_user.id, req_hash
        )
        if cached is not None:
            return cached

    section = db.get(models.Section, section_id)
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")

    for field, value in section_update.model_dump(exclude_unset=True).items():
        setattr(section, field, value)

    commit_or_raise_conflict(db)
    db.refresh(section)

    background_tasks.add_task(trigger_ssg_rebuild, "cms-core-api:section-updated")

    response_model = schemas.SectionResponse.model_validate(section)
    if validated_key:
        store_idempotent_response(
            db,
            validated_key,
            "PATCH",
            request.url.path,
            admin_user.id,
            req_hash,
            status.HTTP_200_OK,
            response_model.model_dump_json(),
        )
    return section


@app.delete("/api/v1/sections/{section_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Sections"])
def delete_section(
    section_id: int,
    _: models.User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    section = db.get(models.Section, section_id)
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")
    db.delete(section)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/api/v1/ssg/trigger", tags=["SSG"])
def manual_ssg_trigger(
    _: models.User = Depends(require_roles("admin", "editor")),
):
    return trigger_ssg_rebuild("cms-core-api:manual-trigger")
