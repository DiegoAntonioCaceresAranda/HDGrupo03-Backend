
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles


@compiles(BigInteger, "sqlite")
def compile_bigint_sqlite(type_, compiler, **kwargs):
    return "INTEGER"

# --------------------------------------------------
# CONFIGURACIÓN DEL ENTORNO
# --------------------------------------------------

ROOT_DIR = Path(__file__).resolve().parents[1]

load_dotenv(ROOT_DIR / ".env.test", override=False)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "No se configuró TEST_DATABASE_URL en .env.test"
    )

os.environ["DATABASE_URL"] = TEST_DATABASE_URL

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "clave-exclusiva-para-pruebas"
)
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_EXPIRE_MINUTES", "60")


# --------------------------------------------------
# BASE DE DATOS SQLITE EN MEMORIA
# --------------------------------------------------

@pytest.fixture
def test_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # Importar la aplicación y los modelos para registrar
    # todas las tablas en SQLAlchemy.
    from app.main import app
    from app.database import Base
    from Modelos.Usuarios.Models.usuario import Usuario
    from Modelos.Roles.Models.rol import Rol

    Base.metadata.create_all(bind=engine)

    yield engine

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session(test_engine):
    from sqlalchemy.orm import sessionmaker

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()


# --------------------------------------------------
# CLIENTE FASTAPI
# --------------------------------------------------

@pytest.fixture
def client(test_engine):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.database import get_db
    from sqlalchemy.orm import sessionmaker

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


# --------------------------------------------------
# USUARIO ACTIVO DE PRUEBA
# --------------------------------------------------

@pytest.fixture
def usuario_activo(db_session):
    from Modelos.Usuarios.Models.usuario import Usuario
    from Modelos.Roles.Models.rol import Rol
    from Modelos.Autenticacion.Models.security import hash_password

    rol = Rol(
        id_rol=1,
        nombre="Administrador",
        descripcion="Rol para pruebas",
    )

    db_session.add(rol)
    db_session.flush()

    usuario = Usuario(
        id_usuario=1,
        codigo="USR-001",
        nombre="Usuario de prueba",
        correo="prueba@collinscafe.com",
        password=hash_password("Prueba123"),
        estado="Activo",
        id_rol=1,
    )

    db_session.add(usuario)
    db_session.commit()

    return usuario


# --------------------------------------------------
# USUARIO INACTIVO DE PRUEBA
# --------------------------------------------------

@pytest.fixture
def usuario_inactivo(db_session):
    from Modelos.Usuarios.Models.usuario import Usuario
    from Modelos.Roles.Models.rol import Rol
    from Modelos.Autenticacion.Models.security import hash_password

    rol = Rol(
        id_rol=1,
        nombre="Administrador",
        descripcion="Rol para pruebas",
    )

    db_session.add(rol)
    db_session.flush()

    usuario = Usuario(
        id_usuario=2,
        codigo="USR-002",
        nombre="Usuario inactivo",
        correo="inactivo@collinscafe.com",
        password=hash_password("Prueba123"),
        estado="Inactivo",
        id_rol=1,
    )

    db_session.add(usuario)
    db_session.commit()

    return usuario
