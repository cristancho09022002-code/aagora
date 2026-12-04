from agora.perfilado.personales import enmascarar_texto


def test_enmascarar_texto():
    texto = "Escribir a ana@correo.com o al 300 123 4567, cédula 1.023.456.789 y radicado 2026001"
    salida = enmascarar_texto(texto)
    assert "ana@" not in salida and "4567" not in salida and "456.789" not in salida
    assert "[CORREO]" in salida and "[TELEFONO]" in salida and "[NUMERO]" in salida
