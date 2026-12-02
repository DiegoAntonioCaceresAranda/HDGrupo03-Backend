import pytest
from sqlalchemy.orm import Session
from Modelos.Ventas.Models.venta import Venta, DetalleVenta
from Modelos.Productos.Models.producto import Producto


# --------------------------------------------------
# DATOS AUXILIARES
# --------------------------------------------------

def crear_producto(db_session, id_producto=1, nombre="Café americano", stock=20):
    producto = Producto(
        id_producto=id_producto,
        codigo=f"PROD-{id_producto:03d}",
        nombre=nombre,
        precio_venta=10.00,
        stock=stock,
        id_categoria=None,
    )

    db_session.add(producto)
    db_session.commit()

    return producto


def crear_venta(
    db_session,
    id_venta=1,
    estado="completada",
    producto_id=1,
):
    venta = Venta(
        id_venta=id_venta,
        ticket=str(1000 + id_venta),
        tipo_orden="local",
        ubicacion="Mesa 1",
        cliente="Cliente de prueba",
        metodo_pago="efectivo",
        subtotal=20,
        descuento_porcentaje=0,
        descuento_monto=0,
        impuesto=0,
        total=20,
        estado=estado,
    )

    venta.detalles.append(
        DetalleVenta(
            id_detalle_venta=id_venta,
            cantidad=2,
            precio_unitario=10,
            producto_id=producto_id,
        )
    )

    db_session.add(venta)
    db_session.commit()

    return venta


def datos_venta(items=None):
    return {
        "tipoOrden": "local",
        "ubicacion": "Mesa 1",
        "cliente": "Cliente de prueba",
        "metodoPago": "efectivo",
        "items": items if items is not None else [
            {
                "productoId": 1,
                "nombre": "Café americano",
                "precioUnitario": 10,
                "cantidad": 2,
            }
        ],
        "subtotal": 20,
        "descuentoPorcentaje": 0,
        "descuentoMonto": 0,
        "impuesto": 0,
        "total": 20,
    }


# --------------------------------------------------
# GET /api/ventas/
# --------------------------------------------------

def test_listar_ventas_sin_registros(client):
    response = client.get("/api/ventas/")

    assert response.status_code == 200
    assert response.json() == []


def test_listar_ventas_completadas(client, db_session):
    crear_producto(db_session)
    crear_venta(db_session, estado="completada")

    response = client.get("/api/ventas/")

    assert response.status_code == 200

    ventas = response.json()

    assert len(ventas) == 1
    assert ventas[0]["id"] == 1
    assert ventas[0]["estado"] == "completada"
    assert ventas[0]["items"][0]["nombre"] == "Café americano"


def test_listar_ventas_no_incluye_pendientes(client, db_session):
    crear_producto(db_session)

    crear_venta(
        db_session,
        id_venta=1,
        estado="completada",
    )

    crear_venta(
        db_session,
        id_venta=2,
        estado="pendiente",
    )

    response = client.get("/api/ventas/")

    assert response.status_code == 200

    ventas = response.json()

    assert len(ventas) == 1
    assert ventas[0]["estado"] == "completada"


# --------------------------------------------------
# POST /api/ventas/
# --------------------------------------------------

def test_registrar_venta_correctamente(client, db_session):
    producto = crear_producto(db_session, stock=20)

    response = client.post(
        "/api/ventas/",
        json=datos_venta(),
    )

    assert response.status_code == 200

    resultado = response.json()

    assert resultado["id"] == 1
    assert resultado["ticket"] == "1001"

    db_session.refresh(producto)

    assert producto.stock == 18


def test_registrar_venta_sin_items(client):
    response = client.post(
        "/api/ventas/",
        json=datos_venta(items=[]),
    )

    assert response.status_code == 400


def test_registrar_venta_producto_inexistente(client):
    datos = datos_venta()
    datos["items"][0]["productoId"] = 999

    response = client.post(
        "/api/ventas/",
        json=datos,
    )

    assert response.status_code == 404


def test_registrar_venta_stock_insuficiente(client, db_session):
    producto = crear_producto(db_session, stock=1)

    response = client.post(
        "/api/ventas/",
        json=datos_venta(),
    )

    assert response.status_code == 400

    db_session.refresh(producto)

    # El stock no debe modificarse si la venta falla.
    assert producto.stock == 1


def test_registrar_venta_descuenta_stock(client, db_session):
    producto = crear_producto(db_session, stock=10)

    datos = datos_venta()
    datos["items"][0]["cantidad"] = 3
    datos["subtotal"] = 30
    datos["total"] = 30

    response = client.post(
        "/api/ventas/",
        json=datos,
    )

    assert response.status_code == 200

    db_session.refresh(producto)

    assert producto.stock == 7


# --------------------------------------------------
# GET /api/ventas/pendientes
# --------------------------------------------------

def test_listar_pendientes_sin_registros(client):
    response = client.get("/api/ventas/pendientes")

    assert response.status_code == 200
    assert response.json() == []


def test_listar_ventas_pendientes(client, db_session):
    crear_producto(db_session)

    crear_venta(
        db_session,
        estado="pendiente",
    )

    response = client.get("/api/ventas/pendientes")

    assert response.status_code == 200

    pendientes = response.json()

    assert len(pendientes) == 1
    assert pendientes[0]["estado"] == "pendiente"
    assert pendientes[0]["items"][0]["nombre"] == "Café americano"


# --------------------------------------------------
# POST /api/ventas/pendientes
# --------------------------------------------------

def test_guardar_venta_pendiente_correctamente(client, db_session):
    producto = crear_producto(db_session, stock=20)

    response = client.post(
        "/api/ventas/pendientes",
        json=datos_venta(),
    )

    assert response.status_code == 200

    resultado = response.json()

    assert resultado["id"] == 1
    assert resultado["estado"] == "pendiente"

    db_session.refresh(producto)

    # Guardar una venta pendiente no descuenta stock.
    assert producto.stock == 20


def test_guardar_venta_pendiente_sin_items(client):
    response = client.post(
        "/api/ventas/pendientes",
        json=datos_venta(items=[]),
    )

    assert response.status_code == 400


def test_reemplazar_venta_pendiente(client, db_session):
    crear_producto(db_session)

    crear_venta(
        db_session,
        id_venta=1,
        estado="pendiente",
    )

    datos = datos_venta()
    datos["pendienteId"] = 1

    response = client.post(
        "/api/ventas/pendientes",
        json=datos,
    )

    assert response.status_code == 200

    pendientes = client.get("/api/ventas/pendientes").json()

    assert len(pendientes) == 1
    assert pendientes[0]["id"] == 2


# --------------------------------------------------
# DELETE /api/ventas/{id_venta}
# --------------------------------------------------

def test_eliminar_venta_pendiente_correctamente(client, db_session):
    crear_producto(db_session)

    crear_venta(
        db_session,
        estado="pendiente",
    )

    response = client.delete("/api/ventas/1")

    assert response.status_code == 200

    pendientes = client.get("/api/ventas/pendientes").json()

    assert pendientes == []


def test_eliminar_venta_inexistente(client):
    response = client.delete("/api/ventas/999")

    assert response.status_code == 404


def test_no_eliminar_venta_completada(client, db_session):
    crear_producto(db_session)

    crear_venta(
        db_session,
        estado="completada",
    )

    response = client.delete("/api/ventas/1")

    assert response.status_code == 400

    venta = db_session.query(Venta).filter(
        Venta.id_venta == 1
    ).first()

    assert venta is not None
    assert venta.estado == "completada"

def test_registrar_venta_con_error_inesperado(
    client,
    db_session,
    monkeypatch
):
    crear_producto(db_session, stock=20)

    def commit_con_error(self):
        raise RuntimeError("Error simulado al registrar venta")

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.post(
        "/api/ventas/",
        json=datos_venta()
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Error al registrar la venta: "
        "Error simulado al registrar venta"
    )

def test_guardar_venta_pendiente_con_error_inesperado(
    client,
    db_session,
    monkeypatch
):
    crear_producto(db_session, stock=20)

    def commit_con_error(self):
        raise RuntimeError("Error simulado al guardar pendiente")

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.post(
        "/api/ventas/pendientes",
        json=datos_venta()
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Error al guardar el pendiente: "
        "Error simulado al guardar pendiente"
    )

def test_cancelar_pendiente_con_error_inesperado(
    client,
    db_session,
    monkeypatch
):
    crear_producto(db_session)

    crear_venta(
        db_session,
        id_venta=1,
        estado="pendiente"
    )

    def commit_con_error(self):
        raise RuntimeError("Error simulado al cancelar pendiente")

    monkeypatch.setattr(Session, "commit", commit_con_error)

    response = client.delete("/api/ventas/1")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Error al cancelar el pendiente: "
        "Error simulado al cancelar pendiente"
    )