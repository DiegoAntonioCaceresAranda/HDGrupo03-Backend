
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from Modelos.Productos.Models.producto import Producto
from Modelos.Categorias.Models.categoria import Categoria
from Modelos.Productos.Routers.router import router as productos_router
import cloudinary.uploader

# --------------------------------------------------
# SIMULAR LA SECUENCIA DE IDs DE POSTGRESQL
# --------------------------------------------------

@pytest.fixture
def mock_postgres_sequence(monkeypatch):
    execute_original = Session.execute

    def execute_simulado(self, statement, *args, **kwargs):
        if "nextval" in str(statement):
            return SimpleNamespace(scalar_one=lambda: 10)

        return execute_original(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", execute_simulado)


# --------------------------------------------------
# DATOS DE PRUEBA
# --------------------------------------------------

@pytest.fixture
def categoria(db_session):
    nueva = Categoria(nombre="Bebidas")
    db_session.add(nueva)
    db_session.commit()
    db_session.refresh(nueva)
    return nueva


@pytest.fixture
def producto(db_session, categoria):
    nuevo = Producto(
        id_producto=1,
        codigo="PROD-001",
        nombre="Café americano",
        precio_venta=Decimal("8.50"),
        stock=20,
        id_categoria=categoria.id_categoria,
        image_url=None,
        image_public_id=None
    )

    db_session.add(nuevo)
    db_session.commit()
    db_session.refresh(nuevo)
    return nuevo


# --------------------------------------------------
# GET /api/productos/
# --------------------------------------------------

def test_listar_productos_correctamente(client, producto):
    response = client.get("/api/productos/")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["nombre"] == "Café americano"


def test_listar_productos_sin_registros(client):
    response = client.get("/api/productos/")

    assert response.status_code == 200
    assert response.json() == []


# --------------------------------------------------
# POST /api/productos/
# --------------------------------------------------

def test_crear_producto_correctamente(
    client, categoria, mock_postgres_sequence
):
    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Capuchino",
            "precio_venta": "12.50",
            "stock": "15",
            "id_categoria": str(categoria.id_categoria)
        }
    )

    assert response.status_code == 201

    datos = response.json()
    assert datos["id_producto"] == 10
    assert datos["codigo"] == "PROD-010"
    assert datos["nombre"] == "Capuchino"
    assert datos["precio_venta"] == 12.50
    assert datos["stock"] == 15


def test_crear_producto_sin_categoria(client, mock_postgres_sequence):
    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Agua mineral",
            "precio_venta": "3.00",
            "stock": "25"
        }
    )

    assert response.status_code == 201
    assert response.json()["id_categoria"] is None


def test_crear_producto_con_categoria_inexistente(client):
    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Producto de prueba",
            "precio_venta": "10.00",
            "stock": "5",
            "id_categoria": "999"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "La categoría seleccionada no existe"
    )


def test_crear_producto_con_imagen(
    client, categoria, mock_postgres_sequence, monkeypatch
):
    def upload_simulado(archivo, folder):
        assert folder == "collinscafe_productos"
        return {
            "public_id": "productos/capuchino",
            "secure_url": "https://ejemplo.com/capuchino.jpg"
        }

    monkeypatch.setattr(
        cloudinary.uploader,
        "upload",
        upload_simulado
    )

    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Capuchino con imagen",
            "precio_venta": "12.50",
            "stock": "10",
            "id_categoria": str(categoria.id_categoria)
        },
        files={
            "imagen": (
                "capuchino.jpg",
                b"imagen-ficticia",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 201
    assert response.json()["image_public_id"] == "productos/capuchino"
    assert response.json()["image_url"] == (
        "https://ejemplo.com/capuchino.jpg"
    )


def test_crear_producto_error_al_subir_imagen(
    client, categoria, monkeypatch
):
    def upload_error(*args, **kwargs):
        raise Exception("Error simulado de Cloudinary")

    monkeypatch.setattr(
        cloudinary.uploader,
        "upload",
        upload_error
    )

    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Producto con error",
            "precio_venta": "10.00",
            "stock": "5",
            "id_categoria": str(categoria.id_categoria)
        },
        files={
            "imagen": (
                "error.jpg",
                b"imagen-ficticia",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 500
    assert "Error al registrar el producto" in response.json()["detail"]


# --------------------------------------------------
# PUT /api/productos/{id_producto}
# --------------------------------------------------

def test_actualizar_producto_correctamente(client, producto):
    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={
            "nombre": "Café americano grande",
            "precio_venta": "10.50",
            "stock": "30"
        }
    )

    assert response.status_code == 200

    datos = response.json()
    assert datos["nombre"] == "Café americano grande"
    assert datos["precio_venta"] == 10.50
    assert datos["stock"] == 30


def test_actualizar_producto_inexistente(client):
    response = client.put(
        "/api/productos/999",
        data={"nombre": "Producto inexistente"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Producto no encontrado"


def test_actualizar_producto_con_categoria_inexistente(
    client, producto
):
    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={"id_categoria": "999"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "La categoría seleccionada no existe"
    )


def test_actualizar_producto_con_nombre_vacio(client, producto):
    nombre_original = producto.nombre

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={"nombre": "   "}
    )

    assert response.status_code == 200
    assert response.json()["nombre"] == nombre_original


def test_actualizar_producto_con_nueva_imagen(
    client, db_session, producto, monkeypatch
):
    producto.image_public_id = "productos/imagen_anterior"
    db_session.commit()

    llamadas = {"destroy": 0, "upload": 0}

    def destroy_simulado(public_id):
        llamadas["destroy"] += 1
        assert public_id == "productos/imagen_anterior"
        return {"result": "ok"}

    def upload_simulado(archivo, folder):
        llamadas["upload"] += 1
        return {
            "public_id": "productos/imagen_nueva",
            "secure_url": "https://ejemplo.com/nueva.jpg"
        }

    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        destroy_simulado
    )
    monkeypatch.setattr(
        cloudinary.uploader,
        "upload",
        upload_simulado
    )

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        files={
            "imagen": (
                "nueva.jpg",
                b"nueva-imagen-ficticia",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 200
    assert response.json()["image_public_id"] == "productos/imagen_nueva"
    assert llamadas["destroy"] == 1
    assert llamadas["upload"] == 1


# --------------------------------------------------
# DELETE /api/productos/{id_producto}
# --------------------------------------------------

def test_eliminar_producto_correctamente(client, producto):
    response = client.delete(
        f"/api/productos/{producto.id_producto}"
    )

    assert response.status_code == 200
    assert response.json()["mensaje"] == (
        "Producto eliminado correctamente"
    )


def test_eliminar_producto_con_imagen(
    client, db_session, producto, monkeypatch
):
    producto.image_public_id = "productos/cafe"
    db_session.commit()

    imagenes_eliminadas = []

    def destroy_simulado(public_id):
        imagenes_eliminadas.append(public_id)
        return {"result": "ok"}

    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        destroy_simulado
    )

    response = client.delete(
        f"/api/productos/{producto.id_producto}"
    )

    assert response.status_code == 200
    assert imagenes_eliminadas == ["productos/cafe"]


def test_eliminar_producto_inexistente(client):
    response = client.delete("/api/productos/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Producto no encontrado"


def test_eliminar_producto_con_ventas_asociadas(
    client, producto, monkeypatch
):
    def commit_error(self):
        raise IntegrityError(
            "DELETE producto",
            {},
            Exception("Foreign key constraint")
        )

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.delete(
        f"/api/productos/{producto.id_producto}"
    )

    assert response.status_code == 409
    assert "ventas o registros asociados" in response.json()["detail"]


# --------------------------------------------------
# PRUEBAS ADICIONALES DE COBERTURA
# --------------------------------------------------

def test_crear_producto_con_error_de_integridad(
    client, categoria, mock_postgres_sequence, monkeypatch
):
    def commit_error(self):
        raise IntegrityError(
            "INSERT producto",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.post(
        "/api/productos/",
        data={
            "nombre": "Producto duplicado",
            "precio_venta": "10.00",
            "stock": "5",
            "id_categoria": str(categoria.id_categoria)
        }
    )

    assert response.status_code == 409
    assert "Error de integridad" in response.json()["detail"]


def test_actualizar_producto_con_categoria_valida(
    client, producto, db_session
):
    nueva_categoria = Categoria(nombre="Postres")
    db_session.add(nueva_categoria)
    db_session.commit()
    db_session.refresh(nueva_categoria)

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={
            "id_categoria": str(nueva_categoria.id_categoria)
        }
    )

    assert response.status_code == 200
    assert response.json()["id_categoria"] == nueva_categoria.id_categoria


def test_actualizar_producto_si_falla_eliminar_imagen_anterior(
    client, db_session, producto, monkeypatch
):
    producto.image_public_id = "productos/imagen_anterior"
    db_session.commit()

    def destroy_error(public_id):
        raise Exception("Error al eliminar imagen anterior")

    def upload_simulado(archivo, folder):
        return {
            "public_id": "productos/imagen_nueva",
            "secure_url": "https://ejemplo.com/nueva.jpg"
        }

    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        destroy_error
    )
    monkeypatch.setattr(
        cloudinary.uploader,
        "upload",
        upload_simulado
    )

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        files={
            "imagen": (
                "nueva.jpg",
                b"imagen-ficticia",
                "image/jpeg"
            )
        }
    )

    assert response.status_code == 200
    assert response.json()["image_public_id"] == "productos/imagen_nueva"


def test_actualizar_producto_con_error_de_integridad(
    client, producto, monkeypatch
):
    def commit_error(self):
        raise IntegrityError(
            "UPDATE producto",
            {},
            Exception("Unique constraint violation")
        )

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={"nombre": "Nuevo nombre"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "No se pudo actualizar: dato duplicado"
    )


def test_actualizar_producto_con_error_inesperado(
    client, producto, monkeypatch
):
    def commit_error(self):
        raise Exception("Error inesperado de base de datos")

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.put(
        f"/api/productos/{producto.id_producto}",
        data={"nombre": "Nombre actualizado"}
    )

    assert response.status_code == 500
    assert "Error al actualizar el producto" in response.json()["detail"]


def test_eliminar_producto_si_falla_eliminar_imagen(
    client, db_session, producto, monkeypatch
):
    producto.image_public_id = "productos/cafe"
    db_session.commit()

    def destroy_error(public_id):
        raise Exception("Error al eliminar imagen de Cloudinary")

    monkeypatch.setattr(
        cloudinary.uploader,
        "destroy",
        destroy_error
    )

    response = client.delete(
        f"/api/productos/{producto.id_producto}"
    )

    assert response.status_code == 200
    assert response.json()["mensaje"] == (
        "Producto eliminado correctamente"
    )


def test_eliminar_producto_con_error_inesperado(
    client, producto, monkeypatch
):
    def commit_error(self):
        raise Exception("Error inesperado al eliminar")

    monkeypatch.setattr(Session, "commit", commit_error)

    response = client.delete(
        f"/api/productos/{producto.id_producto}"
    )

    assert response.status_code == 500
    assert "Error al eliminar" in response.json()["detail"]
