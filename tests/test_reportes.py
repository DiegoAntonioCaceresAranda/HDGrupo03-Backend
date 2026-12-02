
from datetime import datetime, timedelta, timezone

import pytest

from Modelos.Ventas.Models.venta import Venta, DetalleVenta
from Modelos.Productos.Models.producto import Producto
from Modelos.Reportes.Routers import reportes


ZONA = timezone(timedelta(hours=-5))

# Fecha fija para que las pruebas no dependan del día de ejecución.
AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=ZONA)


class FechaFija(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 1, 12, 0, tzinfo=tz)


# --------------------------------------------------
# FUNCIONES AUXILIARES
# --------------------------------------------------

def crear_producto(db_session, id_producto, nombre):
    producto = Producto(
        id_producto=id_producto,
        codigo=f"PROD-{id_producto:03d}",
        nombre=nombre,
        precio_venta=20,
        stock=20,
        id_categoria=None,
    )

    db_session.add(producto)
    db_session.commit()

    return producto


def crear_venta(
    db_session,
    id_venta,
    fecha,
    total,
    tipo_orden="local",
    estado="completada",
    items=None,
):
    venta = Venta(
        id_venta=id_venta,
        ticket=str(1000 + id_venta),
        fecha=fecha,
        tipo_orden=tipo_orden,
        ubicacion="Mesa 1",
        cliente="Cliente de prueba",
        metodo_pago="efectivo",
        subtotal=total,
        descuento_porcentaje=0,
        descuento_monto=0,
        impuesto=0,
        total=total,
        estado=estado,
    )

    for indice, item in enumerate(items or [], start=1):
        venta.detalles.append(
            DetalleVenta(
                id_detalle_venta=id_venta * 100 + indice,
                cantidad=item["cantidad"],
                precio_unitario=item["precio"],
                producto_id=item["producto_id"],
            )
        )

    db_session.add(venta)
    db_session.commit()

    return venta



def preparar_fecha_fija(monkeypatch):
    ventanas = {
        "Hoy": (
            datetime(2026, 12, 1, 0, 0, tzinfo=ZONA),
            datetime(2026, 12, 2, 0, 0, tzinfo=ZONA),
            datetime(2026, 11, 30, 0, 0, tzinfo=ZONA),
            datetime(2026, 12, 1, 0, 0, tzinfo=ZONA),
        ),
        "Esta semana": (
            datetime(2026, 11, 25, 0, 0, tzinfo=ZONA),
            datetime(2026, 12, 2, 0, 0, tzinfo=ZONA),
            datetime(2026, 11, 18, 0, 0, tzinfo=ZONA),
            datetime(2026, 11, 25, 0, 0, tzinfo=ZONA),
        ),
        "Este mes": (
            datetime(2026, 12, 1, 0, 0, tzinfo=ZONA),
            datetime(2027, 1, 1, 0, 0, tzinfo=ZONA),
            datetime(2026, 11, 1, 0, 0, tzinfo=ZONA),
            datetime(2026, 12, 1, 0, 0, tzinfo=ZONA),
        ),
    }

    monkeypatch.setattr(
        reportes,
        "_calcular_ventana",
        lambda rango, ahora: ventanas[rango],
    )



def adaptar_hora_sqlite(monkeypatch):
    # SQLite devuelve la fecha como texto en consultas SQL sin tipado.
    # El formato de hora se prueba independientemente más abajo.
    monkeypatch.setattr(
        reportes,
        "_hora",
        lambda fecha: "12:00 p. m.",
    )


def preparar_reporte_completo(db_session):
    crear_producto(db_session, 1, "Café americano")
    crear_producto(db_session, 2, "Café latte")

    crear_venta(
        db_session,
        id_venta=1,
        fecha=datetime(2026, 11, 30, 10, 0),
        total=40,
        tipo_orden="Delivery",
        items=[
            {
                "producto_id": 1,
                "cantidad": 2,
                "precio": 20,
            }
        ],
    )

    crear_venta(
        db_session,
        id_venta=2,
        fecha=datetime(2026, 11, 29, 15, 0),
        total=60,
        tipo_orden="local",
        items=[
            {
                "producto_id": 2,
                "cantidad": 1,
                "precio": 60,
            }
        ],
    )

    crear_venta(
        db_session,
        id_venta=3,
        fecha=datetime(2026, 11, 20, 11, 0),
        total=50,
        tipo_orden="local",
        items=[
            {
                "producto_id": 1,
                "cantidad": 1,
                "precio": 50,
            }
        ],
    )


# --------------------------------------------------
# FUNCIONES AUXILIARES: FECHAS Y FORMATOS
# --------------------------------------------------

def test_a_zona_convierte_fecha_sin_zona_horaria():
    fecha = datetime(2026, 12, 1, 15, 0)

    resultado = reportes._a_zona(fecha)

    assert resultado.tzinfo == ZONA
    assert resultado.hour == 10


def test_a_zona_conserva_instante_de_fecha_con_zona():
    fecha = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)

    resultado = reportes._a_zona(fecha)

    assert resultado.hour == 10
    assert resultado.tzinfo == ZONA


def test_formato_moneda():
    resultado = reportes._formato_moneda(1234.5)

    assert resultado == "S/ 1,234.50"


def test_formato_moneda_con_valor_nulo():
    resultado = reportes._formato_moneda(None)

    assert resultado == "S/ 0.00"


def test_formato_hora_manana():
    fecha = datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc)

    resultado = reportes._hora(fecha)

    assert resultado == "10:30 a. m."


def test_formato_hora_tarde():
    fecha = datetime(2026, 12, 1, 20, 45, tzinfo=timezone.utc)

    resultado = reportes._hora(fecha)

    assert resultado == "03:45 p. m."


def test_formato_hora_mediodia():
    fecha = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)

    resultado = reportes._hora(fecha)

    assert resultado == "12:00 p. m."


# --------------------------------------------------
# CÁLCULO DE PORCENTAJES
# --------------------------------------------------

def test_cambio_porcentaje_con_incremento():
    resultado = reportes._cambio_porcentaje(150, 100)

    assert resultado == 50.0


def test_cambio_porcentaje_con_disminucion():
    resultado = reportes._cambio_porcentaje(50, 100)

    assert resultado == -50.0


def test_cambio_porcentaje_anterior_cero_y_actual_positivo():
    resultado = reportes._cambio_porcentaje(100, 0)

    assert resultado == 100.0


def test_cambio_porcentaje_ambos_valores_cero():
    resultado = reportes._cambio_porcentaje(0, 0)

    assert resultado == 0.0


# --------------------------------------------------
# CÁLCULO DE VENTANAS DE TIEMPO
# --------------------------------------------------

def test_calcular_ventana_hoy():
    inicio, fin, inicio_anterior, fin_anterior = (
        reportes._calcular_ventana("Hoy", AHORA)
    )

    assert inicio == datetime(2026, 12, 1, 0, 0, tzinfo=ZONA)
    assert fin == datetime(2026, 12, 2, 0, 0, tzinfo=ZONA)
    assert inicio_anterior == datetime(2026, 11, 30, 0, 0, tzinfo=ZONA)
    assert fin_anterior == inicio


def test_calcular_ventana_esta_semana():
    inicio, fin, inicio_anterior, fin_anterior = (
        reportes._calcular_ventana("Esta semana", AHORA)
    )

    assert inicio == datetime(2026, 11, 25, 0, 0, tzinfo=ZONA)
    assert fin == datetime(2026, 12, 2, 0, 0, tzinfo=ZONA)
    assert inicio_anterior == datetime(2026, 11, 18, 0, 0, tzinfo=ZONA)
    assert fin_anterior == inicio


def test_calcular_ventana_este_mes():
    inicio, fin, inicio_anterior, fin_anterior = (
        reportes._calcular_ventana("Este mes", AHORA)
    )

    assert inicio == datetime(2026, 12, 1, 0, 0, tzinfo=ZONA)
    assert fin == datetime(2027, 1, 1, 0, 0, tzinfo=ZONA)
    assert inicio_anterior == datetime(2026, 11, 1, 0, 0, tzinfo=ZONA)
    assert fin_anterior == inicio


def test_calcular_ventana_diciembre_cambia_de_anio():
    fecha = datetime(2026, 12, 15, 12, 0, tzinfo=ZONA)

    inicio, fin, inicio_anterior, _ = (
        reportes._calcular_ventana("Este mes", fecha)
    )

    assert inicio.year == 2026
    assert fin.year == 2027
    assert fin.month == 1
    assert inicio_anterior.year == 2026
    assert inicio_anterior.month == 11


# --------------------------------------------------
# PRODUCTOS DESTACADOS
# --------------------------------------------------

def test_productos_destacados_ordena_por_ventas():
    ventas = [
        {
            "items": [
                {
                    "nombre": "Café americano",
                    "precio_unitario": 10,
                    "cantidad": 2,
                },
                {
                    "nombre": "Café latte",
                    "precio_unitario": 20,
                    "cantidad": 3,
                },
            ]
        }
    ]

    resultado = reportes._productos_destacados(ventas)

    assert resultado[0].nombre == "Café latte"
    assert resultado[0].valor == 60
    assert resultado[0].destacar is True

    assert resultado[1].nombre == "Café americano"
    assert resultado[1].valor == 20
    assert resultado[1].alturaPcntj == 33


def test_productos_destacados_sin_ventas():
    resultado = reportes._productos_destacados([])

    assert resultado == []


def test_productos_destacados_acumula_productos_iguales():
    ventas = [
        {
            "items": [
                {
                    "nombre": "Café americano",
                    "precio_unitario": 10,
                    "cantidad": 2,
                }
            ]
        },
        {
            "items": [
                {
                    "nombre": "Café americano",
                    "precio_unitario": 10,
                    "cantidad": 3,
                }
            ]
        },
    ]

    resultado = reportes._productos_destacados(ventas)

    assert len(resultado) == 1
    assert resultado[0].valor == 50
    assert resultado[0].alturaPcntj == 100


def test_productos_destacados_limita_a_cinco():
    ventas = [
        {
            "items": [
                {
                    "nombre": f"Producto {i}",
                    "precio_unitario": 10,
                    "cantidad": 10 - i,
                }
                for i in range(1, 8)
            ]
        }
    ]

    resultado = reportes._productos_destacados(ventas)

    assert len(resultado) == 5


# --------------------------------------------------
# TRANSACCIONES
# --------------------------------------------------

def test_transacciones_formatea_datos():
    ventas = [
        {
            "ticket": "1001",
            "fecha": datetime(2026, 12, 1, 10, 0, tzinfo=ZONA),
            "total": 25,
            "items": [
                {
                    "nombre": "Café americano",
                    "cantidad": 2,
                }
            ],
        }
    ]

    resultado = reportes._transacciones(ventas)

    assert len(resultado) == 1
    assert resultado[0].ordenId == "#1001"
    assert resultado[0].items == "2x Café americano"
    assert resultado[0].estado == "Completado"
    assert resultado[0].cantidad == "S/ 25.00"


def test_transacciones_ordenadas_de_mas_reciente_a_mas_antigua():
    ventas = [
        {
            "ticket": "1001",
            "fecha": datetime(2026, 11, 29, 10, 0, tzinfo=ZONA),
            "total": 10,
            "items": [],
        },
        {
            "ticket": "1002",
            "fecha": datetime(2026, 11, 30, 10, 0, tzinfo=ZONA),
            "total": 20,
            "items": [],
        },
    ]

    resultado = reportes._transacciones(ventas)

    assert resultado[0].ordenId == "#1002"
    assert resultado[1].ordenId == "#1001"


def test_transacciones_sin_ventas():
    resultado = reportes._transacciones([])

    assert resultado == []


# --------------------------------------------------
# ENDPOINT GET /api/reportes/ventas
# --------------------------------------------------

def test_reporte_ventas_rango_invalido(client):
    response = client.get(
        "/api/reportes/ventas?rango=Anual"
    )

    assert response.status_code == 400
    assert "Rango inválido" in response.json()["detail"]


@pytest.mark.parametrize(
    "rango",
    ["Hoy", "Esta semana", "Este mes"],
)
def test_reporte_ventas_acepta_rangos_validos(
    client,
    monkeypatch,
    rango,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": rango},
    )

    assert response.status_code == 200

    resultado = response.json()

    assert resultado["ganancia"]["total"] == 0
    assert resultado["pedidos"]["total"] == 0
    assert resultado["ticketPromedio"]["cantidad"] == 0
    assert resultado["deliveryPendiente"]["contador"] == 0
    assert resultado["productoDestacado"] == []
    assert resultado["transacciones"] == []


def test_reporte_ventas_por_defecto_usa_esta_semana(
    client,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    response = client.get("/api/reportes/ventas")

    assert response.status_code == 200


def test_reporte_ventas_calcula_resumen_correctamente(
    client,
    db_session,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    preparar_reporte_completo(db_session)

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": "Esta semana"},
    )

    assert response.status_code == 200

    resultado = response.json()

    assert resultado["ganancia"]["total"] == 100
    assert resultado["ganancia"]["cambioPorcentaje"] == 100

    assert resultado["pedidos"]["total"] == 2
    assert resultado["pedidos"]["cambioPorcentaje"] == 100

    assert resultado["ticketPromedio"]["cantidad"] == 50
    assert resultado["ticketPromedio"]["cambioPorcentaje"] == 0

    assert resultado["deliveryPendiente"]["contador"] == 1


def test_reporte_ventas_incluye_productos_destacados(
    client,
    db_session,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    preparar_reporte_completo(db_session)

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": "Esta semana"},
    )

    resultado = response.json()
    productos = resultado["productoDestacado"]

    assert len(productos) == 2
    assert productos[0]["nombre"] == "Café latte"
    assert productos[0]["valor"] == 60
    assert productos[0]["destacar"] is True

    assert productos[1]["nombre"] == "Café americano"
    assert productos[1]["valor"] == 40


def test_reporte_ventas_incluye_transacciones(
    client,
    db_session,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    preparar_reporte_completo(db_session)

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": "Esta semana"},
    )

    resultado = response.json()
    transacciones = resultado["transacciones"]

    assert len(transacciones) == 2

    # Las transacciones deben mostrarse de la más reciente
    # a la más antigua.
    assert transacciones[0]["ordenId"] == "#1001"
    assert transacciones[0]["items"] == "2x Café americano"
    assert transacciones[0]["cantidad"] == "S/ 40.00"

    assert transacciones[1]["ordenId"] == "#1002"
    assert transacciones[1]["items"] == "1x Café latte"


def test_reporte_no_incluye_ventas_pendientes(
    client,
    db_session,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    crear_producto(db_session, 1, "Café americano")

    crear_venta(
        db_session,
        id_venta=1,
        fecha=datetime(2026, 11, 30, 10, 0),
        total=100,
        estado="pendiente",
        items=[
            {
                "producto_id": 1,
                "cantidad": 2,
                "precio": 50,
            }
        ],
    )

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": "Esta semana"},
    )

    resultado = response.json()

    assert resultado["ganancia"]["total"] == 0
    assert resultado["pedidos"]["total"] == 0
    assert resultado["transacciones"] == []


def test_reporte_no_incluye_ventas_fuera_del_periodo(
    client,
    db_session,
    monkeypatch,
):
    preparar_fecha_fija(monkeypatch)
    adaptar_hora_sqlite(monkeypatch)

    crear_venta(
        db_session,
        id_venta=1,
        fecha=datetime(2026, 11, 20, 10, 0),
        total=100,
    )

    response = client.get(
        "/api/reportes/ventas",
        params={"rango": "Esta semana"},
    )

    resultado = response.json()

    assert resultado["ganancia"]["total"] == 0
    assert resultado["pedidos"]["total"] == 0
