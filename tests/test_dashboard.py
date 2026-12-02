
from datetime import datetime as dt, timedelta, timezone

from Modelos.Dashboard.Routers import dashboard
from Modelos.Ventas.Models.venta import Venta
from Modelos.Productos.Models.producto import Producto


ZONA = timezone(timedelta(hours=-5))
AHORA = dt(2026, 12, 1, 12, 0, tzinfo=ZONA)


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================

def crear_producto(db_session, codigo, nombre, stock):
    producto = Producto(
        codigo=codigo,
        nombre=nombre,
        precio_venta=10.00,
        stock=stock,
    )

    db_session.add(producto)
    db_session.commit()
    db_session.refresh(producto)

    return producto


def crear_venta(
    db_session,
    id_venta,
    ticket,
    fecha,
    tipo_orden="Local",
    cliente="Cliente de prueba",
    total=50,
    estado="completada",
):
    venta = Venta(
        id_venta=id_venta,
        ticket=ticket,
        fecha=fecha,
        tipo_orden=tipo_orden,
        cliente=cliente,
        ubicacion=None,
        metodo_pago="Efectivo",
        subtotal=total,
        descuento_porcentaje=0,
        descuento_monto=0,
        impuesto=0,
        total=total,
        estado=estado,
    )

    db_session.add(venta)
    db_session.commit()
    db_session.refresh(venta)

    return venta


def fijar_fecha(monkeypatch):
    class FechaFija(dt):

        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return AHORA.replace(tzinfo=None)

            return AHORA.astimezone(tz)

    monkeypatch.setattr(dashboard, "datetime", FechaFija)


def fecha_utc_sqlite(fecha):
    return fecha.astimezone(timezone.utc).replace(tzinfo=None)


# ============================================================
# PRUEBAS DE FUNCIONES AUXILIARES
# ============================================================

def test_a_zona_convierte_fecha_sin_zona():
    fecha = dt(2026, 12, 1, 17, 0)

    resultado = dashboard._a_zona(fecha)

    assert resultado.tzinfo == ZONA
    assert resultado.hour == 12
    assert resultado.minute == 0


def test_a_zona_convierte_fecha_con_zona():
    fecha = dt(2026, 12, 1, 15, 0, tzinfo=timezone.utc)

    resultado = dashboard._a_zona(fecha)

    assert resultado.tzinfo == ZONA
    assert resultado.hour == 10


def test_formato_moneda_correctamente():
    resultado = dashboard._formato_moneda(1234.5)

    assert resultado == "S/ 1,234.50"


def test_formato_moneda_con_valor_nulo():
    resultado = dashboard._formato_moneda(None)

    assert resultado == "S/ 0.00"


def test_tiempo_relativo_justo_ahora():
    resultado = dashboard._tiempo_relativo(AHORA, AHORA)

    assert resultado == "Justo ahora"


def test_tiempo_relativo_minutos():
    fecha = AHORA - timedelta(minutes=15)

    resultado = dashboard._tiempo_relativo(fecha, AHORA)

    assert resultado == "Hace 15 min"


def test_tiempo_relativo_horas():
    fecha = AHORA - timedelta(hours=3)

    resultado = dashboard._tiempo_relativo(fecha, AHORA)

    assert resultado == "Hace 3 h"


def test_tiempo_relativo_dias():
    fecha = AHORA - timedelta(days=2)

    resultado = dashboard._tiempo_relativo(fecha, AHORA)

    assert resultado == "Hace 2 d"


def test_tiempo_relativo_fecha_futura():
    fecha = AHORA + timedelta(minutes=10)

    resultado = dashboard._tiempo_relativo(fecha, AHORA)

    assert resultado == "Justo ahora"


# ============================================================
# PRUEBAS DEL ENDPOINT DASHBOARD
# ============================================================

def test_dashboard_sin_registros(client, monkeypatch):
    fijar_fecha(monkeypatch)

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    data = response.json()

    assert "quickStats" in data
    assert "attentionOrders" in data
    assert "lowStockProducts" in data
    assert "activity" in data

    assert data["quickStats"]["todaySales"] == 0
    assert data["quickStats"]["todayOrders"] == 0
    assert data["quickStats"]["newCustomersToday"] == 0

    assert data["attentionOrders"] == []
    assert data["lowStockProducts"] == []
    assert data["activity"] == []


def test_dashboard_calcula_estadisticas_del_dia(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(minutes=30),
        total=50,
        cliente="Ana",
    )

    crear_venta(
        db_session,
        2,
        "1002",
        AHORA - timedelta(hours=1),
        total=75,
        cliente="Carlos",
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    stats = response.json()["quickStats"]

    assert stats["todaySales"] == 125
    assert stats["todayOrders"] == 2
    assert stats["newCustomersToday"] == 2


def test_dashboard_no_cuenta_ventas_pendientes(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        fecha_utc_sqlite(AHORA - timedelta(minutes=30)),
        total=45,
        cliente="Ana",
    )

    crear_venta(
        db_session,
        2,
        "1002",
        AHORA - timedelta(minutes=30),
        total=100,
        estado="pendiente",
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    stats = response.json()["quickStats"]

    assert stats["todaySales"] == 45
    assert stats["todayOrders"] == 1


def test_dashboard_excluye_ventas_de_otros_dias(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(hours=1),
        total=50,
    )

    crear_venta(
        db_session,
        2,
        "1002",
        AHORA - timedelta(days=1),
        total=100,
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    stats = response.json()["quickStats"]

    assert stats["todaySales"] == 50
    assert stats["todayOrders"] == 1


def test_dashboard_cuenta_clientes_unicos_y_omite_vacios(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(minutes=10),
        cliente="Ana",
    )

    crear_venta(
        db_session,
        2,
        "1002",
        AHORA - timedelta(minutes=20),
        cliente="ana",
    )

    crear_venta(
        db_session,
        3,
        "1003",
        AHORA - timedelta(minutes=30),
        cliente=" Carlos ",
    )

    crear_venta(
        db_session,
        4,
        "1004",
        AHORA - timedelta(minutes=40),
        cliente="",
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    stats = response.json()["quickStats"]

    assert stats["newCustomersToday"] == 2


def test_dashboard_incluye_pedidos_delivery(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(minutes=15),
        tipo_orden="Delivery",
        cliente="Ana",
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    pedidos = response.json()["attentionOrders"]

    assert len(pedidos) == 1
    assert pedidos[0]["orderId"] == "#1001"


def test_dashboard_delivery_sin_cliente(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(minutes=15),
        tipo_orden="Delivery",
        cliente=None,
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    pedidos = response.json()["attentionOrders"]

    assert len(pedidos) == 1


def test_dashboard_limita_delivery_a_cinco(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    for i in range(1, 8):
        crear_venta(
            db_session,
            i,
            str(1000 + i),
            AHORA - timedelta(minutes=i),
            tipo_orden="Delivery",
        )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    pedidos = response.json()["attentionOrders"]

    assert len(pedidos) == 5
    assert pedidos[0]["orderId"] == "#1001"
    assert pedidos[-1]["orderId"] == "#1005"


def test_dashboard_muestra_productos_con_stock_bajo(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_producto(
        db_session,
        "P001",
        "Café americano",
        5,
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    productos = response.json()["lowStockProducts"]

    assert len(productos) == 1


def test_dashboard_limita_stock_bajo_a_cinco(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    for i in range(1, 8):
        crear_producto(
            db_session,
            f"P00{i}",
            f"Producto {i}",
            i,
        )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    productos = response.json()["lowStockProducts"]

    assert len(productos) == 5


def test_dashboard_actividad_incluye_ventas_recientes(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        fecha_utc_sqlite(AHORA - timedelta(minutes=30)),
        total=45,
        cliente="Ana",
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    actividad = response.json()["activity"]

    assert len(actividad) == 1
    assert actividad[0]["id"] == "venta-1"
    assert actividad[0]["type"] == "order"
    assert "Venta #1001 registrada para Ana" in actividad[0]["message"]
    assert "S/ 45.00" in actividad[0]["message"]
    assert actividad[0]["time"] == "Hace 30 min"


def test_dashboard_actividad_incluye_alertas_de_stock(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_producto(
        db_session,
        "P001",
        "Café americano",
        5,
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    actividad = response.json()["activity"]

    assert len(actividad) >= 1
    assert any(item["type"] == "stock" for item in actividad)


def test_dashboard_actividad_combina_ventas_y_stock(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    crear_venta(
        db_session,
        1,
        "1001",
        AHORA - timedelta(minutes=30),
        total=45,
        cliente="Ana",
    )

    crear_producto(
        db_session,
        "P001",
        "Café americano",
        5,
    )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    actividad = response.json()["activity"]

    tipos = [item["type"] for item in actividad]

    assert "order" in tipos
    assert "stock" in tipos


def test_dashboard_limita_actividad_a_ocho(
    client,
    db_session,
    monkeypatch,
):
    fijar_fecha(monkeypatch)

    for i in range(1, 11):
        crear_venta(
            db_session,
            i,
            str(1000 + i),
            AHORA - timedelta(minutes=i),
            total=20,
        )

    response = client.get("/api/dashboard")

    assert response.status_code == 200

    actividad = response.json()["activity"]

    assert len(actividad) <= 8
