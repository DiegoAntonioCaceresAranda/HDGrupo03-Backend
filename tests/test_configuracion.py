
import os

def test_entorno_de_pruebas_configurado():
    assert os.getenv("DATABASE_URL") is not None

def test_clave_jwt_de_pruebas_configurada():
    assert os.getenv("JWT_SECRET_KEY") is not None

def test_base_de_datos_de_pruebas_es_independiente():
    assert os.getenv("TEST_DATABASE_URL") == os.getenv("DATABASE_URL")
