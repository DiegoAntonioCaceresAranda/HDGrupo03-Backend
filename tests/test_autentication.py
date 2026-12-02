
import pytest
from jose import jwt
from types import SimpleNamespace
from fastapi import HTTPException

from Modelos.Autenticacion.Models import security


def test_hash_password_genera_hash():
    password = "CollinsCafe123"

    hashed_password = security.hash_password(password)

    assert hashed_password != password
    assert isinstance(hashed_password, str)
    assert len(hashed_password) > 0


def test_verify_password_correcta():
    password = "CollinsCafe123"
    hashed_password = security.hash_password(password)

    resultado = security.verify_password(
        password,
        hashed_password
    )

    assert resultado is True


def test_verify_password_incorrecta():
    password = "CollinsCafe123"
    hashed_password = security.hash_password(password)

    resultado = security.verify_password(
        "ContraseñaIncorrecta",
        hashed_password
    )

    assert resultado is False


def test_verify_password_hash_invalido():
    resultado = security.verify_password(
        "CollinsCafe123",
        "hash-invalido"
    )

    assert resultado is False


def test_create_access_token():
    datos = {"sub": "1"}

    token = security.create_access_token(datos)

    payload = jwt.decode(
        token,
        security.SECRET_KEY,
        algorithms=[security.ALGORITHM]
    )

    assert payload["sub"] == "1"
    assert "exp" in payload


def test_create_access_token_sin_clave_secreta(monkeypatch):
    monkeypatch.setattr(security, "SECRET_KEY", None)

    with pytest.raises(RuntimeError) as error:
        security.create_access_token({"sub": "1"})

    assert "Falta configurar JWT_SECRET_KEY" in str(error.value)

class FakeQuery:
    def __init__(self, usuario):
        self.usuario = usuario

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self.usuario


class FakeDB:
    def __init__(self, usuario):
        self.usuario = usuario

    def query(self, modelo):
        return FakeQuery(self.usuario)


def crear_usuario_prueba(estado="Activo"):
    return SimpleNamespace(
        id_usuario=1,
        codigo="USR-001",
        nombre="Usuario de prueba",
        correo="prueba@collinscafe.com",
        estado=estado,
        id_rol=1
    )


def test_get_current_user_token_valido():
    usuario = crear_usuario_prueba()
    db = FakeDB(usuario)

    token = security.create_access_token({"sub": "1"})

    resultado = security.get_current_user(token, db)

    assert resultado == usuario


def test_get_current_user_token_invalido():
    db = FakeDB(crear_usuario_prueba())

    with pytest.raises(HTTPException) as error:
        security.get_current_user("token-invalido", db)

    assert error.value.status_code == 401


def test_get_current_user_usuario_inexistente():
    db = FakeDB(None)

    token = security.create_access_token({"sub": "1"})

    with pytest.raises(HTTPException) as error:
        security.get_current_user(token, db)

    assert error.value.status_code == 401


def test_get_current_user_usuario_inactivo():
    usuario = crear_usuario_prueba(estado="Inactivo")
    db = FakeDB(usuario)

    token = security.create_access_token({"sub": "1"})

    with pytest.raises(HTTPException) as error:
        security.get_current_user(token, db)

    assert error.value.status_code == 403


def test_get_current_user_token_sin_sub():
    db = FakeDB(crear_usuario_prueba())

    token = security.create_access_token({"otro_campo": "1"})

    with pytest.raises(HTTPException) as error:
        security.get_current_user(token, db)

    assert error.value.status_code == 401


def test_login_correcto(client, usuario_activo):
    response = client.post(
        "/api/auth/login",
        json={
            "correo": "prueba@collinscafe.com",
            "password": "Prueba123",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["usuario"]["correo"] == "prueba@collinscafe.com"
    assert data["usuario"]["estado"] == "Activo"


def test_login_con_password_incorrecto(client, usuario_activo):
    response = client.post(
        "/api/auth/login",
        json={
            "correo": "prueba@collinscafe.com",
            "password": "PasswordIncorrecto",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Correo o contraseña incorrectos"
    )


def test_login_con_correo_inexistente(client):
    response = client.post(
        "/api/auth/login",
        json={
            "correo": "inexistente@collinscafe.com",
            "password": "Prueba123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Correo o contraseña incorrectos"
    )


def test_login_usuario_inactivo(client, usuario_inactivo):
    response = client.post(
        "/api/auth/login",
        json={
            "correo": "inactivo@collinscafe.com",
            "password": "Prueba123",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Tu cuenta está inactiva"


def test_obtener_usuario_actual_con_token(client, usuario_activo):
    login_response = client.post(
        "/api/auth/login",
        json={
            "correo": "prueba@collinscafe.com",
            "password": "Prueba123",
        },
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id_usuario"] == 1
    assert data["nombre"] == "Usuario de prueba"
    assert data["correo"] == "prueba@collinscafe.com"


def test_obtener_usuario_actual_sin_token(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_obtener_usuario_actual_con_token_invalido(client):
    response = client.get(
        "/api/auth/me",
        headers={
            "Authorization": "Bearer token-invalido"
        },
    )

    assert response.status_code == 401
