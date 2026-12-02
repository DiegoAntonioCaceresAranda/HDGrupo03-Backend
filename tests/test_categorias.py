
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from Modelos.Categorias.Models.categoria import Categoria


# --------------------------------------------------
# LISTAR CATEGORÍAS
# --------------------------------------------------

def test_listar_categorias_correctamente(client, db_session):
    categorias = [
        Categoria(id_categoria=1, nombre="Bebidas"),
        Categoria(id_categoria=2, nombre="Postres"),
    ]

    db_session.add_all(categorias)
    db_session.commit()

    response = client.get("/api/categorias/")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["nombre"] == "Bebidas"
    assert response.json()[1]["nombre"] == "Postres"


def test_listar_categorias_sin_registros(client):
    response = client.get("/api/categorias/")

    assert response.status_code == 200
    assert response.json() == []


# --------------------------------------------------
# CREAR CATEGORÍAS
# --------------------------------------------------

def test_crear_categoria_correctamente(client):
    datos = {
        "nombre": "Bebidas"
    }

    response = client.post("/api/categorias/", json=datos)

    assert response.status_code == 201
    assert response.json()["nombre"] == "Bebidas"
    assert response.json()["id_categoria"] is not None


def test_crear_categoria_duplicada(client, db_session):
    categoria = Categoria(nombre="Bebidas")
    db_session.add(categoria)
    db_session.commit()

    response = client.post(
        "/api/categorias/",
        json={"nombre": "Bebidas"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "La categoría ya está registrada"
    )


def test_crear_categoria_con_nombre_vacio(client):
    response = client.post(
        "/api/categorias/",
        json={"nombre": ""}
    )

    # El schema actual permite cadenas vacías.
    # El endpoint no tiene una validación explícita para ellas.
    assert response.status_code == 201
    assert response.json()["nombre"] == ""


# --------------------------------------------------
# ACTUALIZAR CATEGORÍAS
# --------------------------------------------------

def test_actualizar_categoria_correctamente(client, db_session):
    categoria = Categoria(
        id_categoria=1,
        nombre="Bebidas"
    )
    db_session.add(categoria)
    db_session.commit()

    response = client.put(
        "/api/categorias/1",
        json={"nombre": "Bebidas frías"}
    )

    assert response.status_code == 200
    assert response.json()["nombre"] == "Bebidas frías"


def test_actualizar_categoria_inexistente(client):
    response = client.put(
        "/api/categorias/999",
        json={"nombre": "Nueva categoría"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Categoría no encontrada"
    )


def test_actualizar_categoria_con_nombre_duplicado(
    client,
    db_session
):
    categorias = [
        Categoria(id_categoria=1, nombre="Bebidas"),
        Categoria(id_categoria=2, nombre="Postres"),
    ]

    db_session.add_all(categorias)
    db_session.commit()

    response = client.put(
        "/api/categorias/1",
        json={"nombre": "Postres"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "El nombre de la categoría ya está registrado"
    )


# --------------------------------------------------
# ELIMINAR CATEGORÍAS
# --------------------------------------------------

def test_eliminar_categoria_correctamente(client, db_session):
    categoria = Categoria(
        id_categoria=1,
        nombre="Bebidas"
    )
    db_session.add(categoria)
    db_session.commit()

    response = client.delete("/api/categorias/1")

    assert response.status_code == 200
    assert response.json()["mensaje"] == (
        "Categoría eliminada correctamente"
    )

    categoria_eliminada = db_session.query(Categoria).filter(
        Categoria.id_categoria == 1
    ).first()

    assert categoria_eliminada is None


def test_eliminar_categoria_inexistente(client):
    response = client.delete("/api/categorias/999")

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Categoría no encontrada"
    )

def test_crear_categoria_con_error_de_integridad(
    client,
    monkeypatch
):
    def commit_con_error(self):
        raise IntegrityError(
            "INSERT categoria",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.post(
        "/api/categorias/",
        json={"nombre": "Nueva categoría"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se pudo crear la categoría. "
        "Verifica que el nombre sea único."
    )

def test_actualizar_categoria_con_error_de_integridad(
    client,
    db_session,
    monkeypatch
):
    categoria = Categoria(
        id_categoria=1,
        nombre="Bebidas"
    )

    db_session.add(categoria)
    db_session.commit()

    def commit_con_error(self):
        raise IntegrityError(
            "UPDATE categoria",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.put(
        "/api/categorias/1",
        json={"nombre": "Bebidas frías"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se pudo actualizar: existe un dato duplicado"
    )