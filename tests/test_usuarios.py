from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from Modelos.Roles.Models.rol import Rol

from Modelos.Usuarios.Models.usuario import Usuario
from Modelos.Autenticacion.Models.security import (
    create_access_token,
    hash_password,
    verify_password,
)


# --------------------------------------------------
# LISTAR USUARIOS
# --------------------------------------------------

def test_listar_usuarios_con_token(client, usuario_activo):
    token = create_access_token({"sub": str(usuario_activo.id_usuario)})

    response = client.get(
        "/api/usuarios/",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert isinstance(response.json(), list)
    assert len(response.json()) == 1
    assert response.json()[0]["correo"] == "prueba@collinscafe.com"


def test_listar_usuarios_sin_token(client):
    response = client.get("/api/usuarios/")

    assert response.status_code == 401


# --------------------------------------------------
# CREAR USUARIO
# --------------------------------------------------

def test_crear_usuario_correctamente(
    client,
    usuario_activo,
    db_session,
    monkeypatch
):
    # Simular la generación del ID de PostgreSQL.
    # SQLite no implementa pg_get_serial_sequence().
    ejecutar_original = Session.execute

    def ejecutar_simulado(self, statement, *args, **kwargs):
        if "pg_get_serial_sequence" in str(statement):
            return SimpleNamespace(scalar_one=lambda: 3)

        return ejecutar_original(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", ejecutar_simulado)

    datos = {
        "nombre": "Nuevo Usuario",
        "correo": "nuevo@collinscafe.com",
        "password": "NuevaClave123",
        "estado": "Activo",
        "id_rol": 1
    }

    response = client.post("/api/usuarios/", json=datos)

    assert response.status_code == 201

    resultado = response.json()

    assert resultado["id_usuario"] == 3
    assert resultado["codigo"] == "USR-003"
    assert resultado["nombre"] == "Nuevo Usuario"
    assert resultado["correo"] == "nuevo@collinscafe.com"
    assert resultado["estado"] == "Activo"

    # Verificar que la contraseña se almacenó cifrada (hasheada).
    usuario_guardado = db_session.query(Usuario).filter(
        Usuario.correo == "nuevo@collinscafe.com"
    ).first()

    assert usuario_guardado is not None
    assert usuario_guardado.password != "NuevaClave123"
    assert verify_password(
        "NuevaClave123",
        usuario_guardado.password
    )


def test_crear_usuario_con_correo_duplicado(client, usuario_activo):
    datos = {
        "nombre": "Otro Usuario",
        "correo": "prueba@collinscafe.com",
        "password": "Clave123",
        "estado": "Activo",
        "id_rol": 1
    }

    response = client.post("/api/usuarios/", json=datos)

    assert response.status_code == 409
    assert response.json()["detail"] == "El correo ya está registrado"


def test_crear_usuario_con_rol_inexistente(client):
    datos = {
        "nombre": "Usuario sin rol",
        "correo": "sinrol@collinscafe.com",
        "password": "Clave123",
        "estado": "Activo",
        "id_rol": 999
    }

    response = client.post("/api/usuarios/", json=datos)

    assert response.status_code == 400
    assert response.json()["detail"] == "El rol seleccionado no existe"


# --------------------------------------------------
# ACTUALIZAR USUARIO
# --------------------------------------------------

def test_actualizar_usuario_correctamente(client, usuario_activo):
    datos = {
        "nombre": "Nombre Actualizado"
    }

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json=datos
    )

    assert response.status_code == 200
    assert response.json()["nombre"] == "Nombre Actualizado"


def test_actualizar_usuario_inexistente(client):
    response = client.put(
        "/api/usuarios/999",
        json={"nombre": "Nombre"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Usuario no encontrado"


def test_actualizar_usuario_con_rol_inexistente(
    client,
    usuario_activo
):
    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"id_rol": 999}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "El rol seleccionado no existe"


def test_actualizar_usuario_con_correo_duplicado(
    client,
    usuario_activo,
    db_session
):
    segundo_usuario = Usuario(
        id_usuario=2,
        codigo="USR-002",
        nombre="Segundo Usuario",
        correo="segundo@collinscafe.com",
        password=hash_password("Clave123"),
        estado="Activo",
        id_rol=1
    )

    db_session.add(segundo_usuario)
    db_session.commit()

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"correo": "segundo@collinscafe.com"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "El correo ya está registrado"


def test_actualizar_usuario_no_modifica_password_vacio(
    client,
    usuario_activo,
    db_session
):
    password_original = usuario_activo.password

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"password": ""}
    )

    assert response.status_code == 200

    db_session.refresh(usuario_activo)

    assert usuario_activo.password == password_original


def test_actualizar_password_correctamente(
    client,
    usuario_activo,
    db_session
):
    nueva_password = "NuevaClave456"

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"password": nueva_password}
    )

    assert response.status_code == 200

    db_session.refresh(usuario_activo)

    assert usuario_activo.password != nueva_password
    assert verify_password(nueva_password, usuario_activo.password)


# --------------------------------------------------
# ELIMINAR USUARIO
# --------------------------------------------------

def test_eliminar_usuario_correctamente(
    client,
    usuario_activo,
    db_session
):
    id_usuario = usuario_activo.id_usuario

    response = client.delete(f"/api/usuarios/{id_usuario}")

    assert response.status_code == 200
    assert response.json()["mensaje"] == "Usuario eliminado correctamente"

    usuario_eliminado = db_session.query(Usuario).filter(
        Usuario.id_usuario == id_usuario
    ).first()

    assert usuario_eliminado is None


def test_eliminar_usuario_inexistente(client):
    response = client.delete("/api/usuarios/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Usuario no encontrado"


# --------------------------------------------------
# PRUEBAS ADICIONALES DE COBERTURA
# --------------------------------------------------

def test_crear_usuario_con_error_de_integridad(
    client,
    usuario_activo,
    monkeypatch
):
    ejecutar_original = Session.execute

    def ejecutar_simulado(self, statement, *args, **kwargs):
        if "pg_get_serial_sequence" in str(statement):
            return SimpleNamespace(scalar_one=lambda: 3)

        return ejecutar_original(self, statement, *args, **kwargs)

    def commit_error(self):
        raise IntegrityError(
            "INSERT usuario",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "execute", ejecutar_simulado)
    monkeypatch.setattr(Session, "commit", commit_error)

    datos = {
        "nombre": "Usuario con error",
        "correo": "error@collinscafe.com",
        "password": "Clave123",
        "estado": "Activo",
        "id_rol": 1
    }

    response = client.post("/api/usuarios/", json=datos)

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se pudo crear el usuario. "
        "Verifica que el correo y el código sean únicos."
    )


def test_actualizar_usuario_no_permite_modificar_codigo(
    client,
    usuario_activo
):
    codigo_original = usuario_activo.codigo

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={
            "codigo": "USR-002"
        }
    )

    assert response.status_code == 200
    assert response.json()["codigo"] == codigo_original


def test_actualizar_usuario_con_error_de_integridad(
    client,
    usuario_activo,
    monkeypatch
):
    def commit_error(self):
        raise IntegrityError(
            "UPDATE usuario",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"nombre": "Nombre actualizado"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se pudo actualizar: existe un dato duplicado"
    )


def test_actualizar_usuario_con_rol_valido(
    client,
    usuario_activo
):
    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={"id_rol": usuario_activo.id_rol}
    )

    assert response.status_code == 200
    assert response.json()["id_rol"] == usuario_activo.id_rol

def test_actualizar_usuario_con_correo_valido(
    client,
    usuario_activo
):
    response = client.put(
        f"/api/usuarios/{usuario_activo.id_usuario}",
        json={
            "correo": "nuevo@collinscafe.com"
        }
    )

    assert response.status_code == 200
    assert response.json()["correo"] == "nuevo@collinscafe.com"