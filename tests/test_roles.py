
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from Modelos.Roles.Models.rol import Rol
from Modelos.Usuarios.Models.usuario import Usuario


# --------------------------------------------------
# LISTAR ROLES
# --------------------------------------------------

def test_listar_roles_correctamente(client, usuario_activo, db_session):
    segundo_rol = Rol(
        id_rol=2,
        nombre="Cajero",
        descripcion="Rol de cajero"
    )
    db_session.add(segundo_rol)
    db_session.commit()

    response = client.get("/api/roles/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["nombre"] == "Administrador"
    assert response.json()[1]["nombre"] == "Cajero"


def test_listar_roles_sin_registros(client):
    response = client.get("/api/roles/")

    assert response.status_code == 200
    assert response.json() == []


# --------------------------------------------------
# CREAR ROLES
# --------------------------------------------------

def test_crear_rol_correctamente(client, usuario_activo):
    datos = {
        "nombre": "Cajero",
        "descripcion": "Rol encargado de las ventas"
    }

    response = client.post("/api/roles/", json=datos)

    assert response.status_code == 201

    resultado = response.json()

    assert resultado["nombre"] == "Cajero"
    assert resultado["descripcion"] == "Rol encargado de las ventas"
    assert resultado["id_rol"] is not None


def test_crear_rol_elimina_espacios_del_nombre(client, usuario_activo):
    datos = {
        "nombre": "  Supervisor  ",
        "descripcion": "Rol de supervisor"
    }

    response = client.post("/api/roles/", json=datos)

    assert response.status_code == 201
    assert response.json()["nombre"] == "Supervisor"


def test_crear_rol_con_nombre_vacio(client):
    datos = {
        "nombre": "   ",
        "descripcion": "Rol sin nombre"
    }

    response = client.post("/api/roles/", json=datos)

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "El nombre del rol no puede estar vacío"
    )


def test_crear_rol_duplicado(client, usuario_activo):
    datos = {
        "nombre": "Administrador",
        "descripcion": "Otro administrador"
    }

    response = client.post("/api/roles/", json=datos)

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Ya existe un rol con ese nombre"
    )


# --------------------------------------------------
# ACTUALIZAR ROLES
# --------------------------------------------------

def test_actualizar_rol_correctamente(client, usuario_activo):
    datos = {
        "nombre": "Super Administrador",
        "descripcion": "Rol actualizado"
    }

    response = client.put("/api/roles/1", json=datos)

    assert response.status_code == 200
    assert response.json()["nombre"] == "Super Administrador"
    assert response.json()["descripcion"] == "Rol actualizado"


def test_actualizar_rol_inexistente(client):
    response = client.put(
        "/api/roles/999",
        json={"nombre": "Nuevo rol"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Rol no encontrado"


def test_actualizar_rol_sin_campos(client, usuario_activo):
    response = client.put("/api/roles/1", json={})

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "No se enviaron campos para actualizar"
    )


def test_actualizar_rol_con_nombre_vacio(client, usuario_activo):
    response = client.put(
        "/api/roles/1",
        json={"nombre": "   "}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "El nombre del rol no puede estar vacío"
    )


def test_actualizar_rol_con_nombre_duplicado(
    client,
    usuario_activo,
    db_session
):
    segundo_rol = Rol(
        id_rol=2,
        nombre="Cajero",
        descripcion="Rol de cajero"
    )

    db_session.add(segundo_rol)
    db_session.commit()

    response = client.put(
        "/api/roles/1",
        json={"nombre": "Cajero"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Ya existe otro rol con ese nombre"
    )


# --------------------------------------------------
# ELIMINAR ROLES
# --------------------------------------------------

def test_eliminar_rol_correctamente(
    client,
    usuario_activo,
    db_session
):
    response = client.delete("/api/roles/1")

    assert response.status_code == 200
    assert response.json()["mensaje"] == (
        "Rol eliminado correctamente"
    )
    assert response.json()["id_rol"] == 1

    rol_eliminado = db_session.query(Rol).filter(
        Rol.id_rol == 1
    ).first()

    assert rol_eliminado is None


def test_eliminar_rol_inexistente(client):
    response = client.delete("/api/roles/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Rol no encontrado"


def test_eliminar_rol_relacionado_con_usuario(
    client,
    usuario_activo,
    monkeypatch
):
    def commit_con_error(self):
        raise IntegrityError(
            "DELETE FROM rol",
            {},
            Exception("Foreign key constraint failed")
        )

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.delete("/api/roles/1")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se puede eliminar el rol porque está relacionado "
        "con otros registros"
    )


# --------------------------------------------------
# BUSCAR ROLES
# --------------------------------------------------

def test_buscar_roles_por_nombre(client, usuario_activo, db_session):
    segundo_rol = Rol(
        id_rol=2,
        nombre="Cajero",
        descripcion="Rol de cajero"
    )

    db_session.add(segundo_rol)
    db_session.commit()

    response = client.get(
        "/api/roles/buscar",
        params={"nombre": "caj"}
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["nombre"] == "Cajero"


def test_buscar_roles_sin_coincidencias(client, usuario_activo):
    response = client.get(
        "/api/roles/buscar",
        params={"nombre": "inexistente"}
    )

    assert response.status_code == 200
    assert response.json() == []
