import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.auth import hash_password
from app.config import settings


def seed_database(db: Session) -> None:
    """Seed default users, posts, and landing sections idempotently."""
    default_users = [
        ("admin@simplecms.mx", "Aaron Santos", settings.admin_default_password, "admin"),
        ("editor@simplecms.mx", "Equipo Editorial", settings.editor_default_password, "editor"),
        ("lector@simplecms.mx", "Visitante Lector", settings.lector_default_password, "lector"),
    ]
    for email, full_name, raw_pwd, role in default_users:
        existing = db.scalar(select(models.User).where(models.User.email == email))
        if existing is None:
            db.add(
                models.User(
                    email=email,
                    full_name=full_name,
                    hashed_password=hash_password(raw_pwd),
                    role=role,
                    is_active=True,
                )
            )
    db.commit()

    if db.scalar(select(models.Post.id).limit(1)) is None:
        now = datetime.now(timezone.utc)
        initial_posts = [
            models.Post(
                title="Bienvenido a Simple CMS",
                slug="bienvenido-a-simple-cms",
                summary="Publicación de bienvenida gestionada desde SimpleCMS v2.",
                content=(
                    "Esta es la publicación de bienvenida del sitio. Todo lo que ves aquí se "
                    "administra desde el Panel: sin tocar código, el equipo decide qué se publica "
                    "y el generador SSG lo despliega al instante en el DevBlog."
                ),
                author="Equipo editorial",
                category="Plataforma",
                tags="cms,ssg,fastapi",
                status="PUBLICADO",
                is_published=True,
                published_at=now,
            ),
            models.Post(
                title="Proyecto Sofi: gestión de lotes y terrenos",
                slug="proyecto-sofi",
                summary="Sistema web con base de datos para control de lotes, ventas y clientes.",
                content=(
                    "Sofi es un sistema para gestionar la venta de lotes y terrenos: lleva el "
                    "registro de qué terrenos ya se vendieron, cuáles están libres y guarda la "
                    "información de los clientes, para mantener la administración clara y ordenada."
                ),
                author="Aaron Santos",
                category="Proyectos",
                tags="web,sql,arquitectura",
                status="PUBLICADO",
                is_published=True,
                published_at=now,
            ),
            models.Post(
                title="EditorConDeshacer.java: pilas en acción",
                slug="editor-con-deshacer",
                summary="Implementación de Stack en Java con exportación a TXT y CSV.",
                content=(
                    "Implementación de una pila (Stack) en Java para deshacer acciones en un editor "
                    "de texto, con exportación a TXT y CSV. Una práctica de Estructura de Datos "
                    "convertida en herramienta útil."
                ),
                author="Aaron Santos",
                category="Java",
                tags="java,stack,estructuras-de-datos",
                status="PUBLICADO",
                is_published=True,
                published_at=now,
            ),
            models.Post(
                title="Hola primera prueba",
                slug="ozi-ok",
                summary="Entrada migrada desde la base local inicial de SimpleCMS.",
                content="en esta primera publicacion hacemos esto esto y aquello",
                author="Aaron Enrique Santos",
                category="General",
                tags="migracion,prueba",
                status="BORRADOR",
                is_published=False,
                published_at=None,
            ),
            models.Post(
                title="Novedades de la semana",
                slug="novedades-de-la-semana",
                summary="Borrador de ejemplo para validar flujo editorial y reglas HTTP 204/409.",
                content=(
                    "Un borrador de ejemplo para mostrar el panel: mientras esté como BORRADOR, "
                    "nadie lo ve en el sitio público y puede eliminarse (204 No Content). "
                    "Al publicarlo, aparece en el DevBlog estático mediante SSG."
                ),
                author="Ana García",
                category="Editorial",
                tags="borrador,workflow",
                status="BORRADOR",
                is_published=False,
                published_at=None,
            ),
        ]
        db.add_all(initial_posts)
        db.commit()

    if db.scalar(select(models.Section.id).limit(1)) is None:
        initial_sections = [
            models.Section(
                key_name="hero",
                title="Tu próxima gran idea empieza aquí",
                subtitle="Hero · DevBlog",
                content="Presenta tu proyecto con un mensaje claro y atractivo.",
                order=1,
                is_active=True,
            ),
            models.Section(
                key_name="about",
                title="Sobre Aaron Santos",
                subtitle="Quiénes somos",
                content=(
                    "Mi enfoque abarca el desarrollo de aplicaciones web con diseño moderno, "
                    "estructuras de datos avanzadas en Java, análisis y arquitectura de software, "
                    "así como prototipado de soluciones monetizables."
                ),
                metadata_json=json.dumps(
                    {
                        "role": "Software Engineer Student",
                        "location": "Suchiapa, Chiapas, México",
                        "university": "UPChiapas (IT2iD)",
                        "skills": [
                            "Java / OOP",
                            "HTML5 / CSS3 / JS ES6",
                            "AWS Cloud",
                            "Estructura de Datos",
                            "UI/UX Design",
                            "MySQL / PostgreSQL",
                        ],
                    },
                    ensure_ascii=False,
                ),
                order=2,
                is_active=True,
            ),
            models.Section(
                key_name="contact",
                title="Contacto",
                subtitle="Hablemos",
                content="Invita a tus visitantes a ponerse en contacto contigo.",
                order=3,
                is_active=True,
            ),
            models.Section(
                key_name="product_hero",
                title="SimpleCMS Cloud — Publica sitios estáticos a velocidad CDN",
                subtitle="Plataforma Jamstack + SSG + Métricas",
                content=(
                    "Administra tu contenido con control de roles, compila HTML estático seguro "
                    "sin dependencias en tiempo de ejecución y mide cada visita sin bloquear el render."
                ),
                order=4,
                is_active=True,
            ),
            models.Section(
                key_name="product_features",
                title="Arquitectura desacoplada lista para producción",
                subtitle="Por qué elegir SimpleCMS",
                content=(
                    "API REST idempotente en FastAPI + PostgreSQL, generador estático autónomo, "
                    "telemetría con sendBeacon y CDN global con disponibilidad del 100%."
                ),
                order=5,
                is_active=True,
            ),
            models.Section(
                key_name="cms_landing_hero",
                title="SimpleCMS v2: Contenido editorial con generación estática real",
                subtitle="CMS + SSG + Métricas",
                content=(
                    "Inicia sesión según tu rol, gestiona borradores y publicaciones, actualiza "
                    "secciones de landing y dispara la compilación estática hacia CDN en un clic."
                ),
                order=6,
                is_active=True,
            ),
        ]
        db.add_all(initial_sections)
        db.commit()
