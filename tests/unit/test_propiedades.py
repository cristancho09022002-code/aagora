"""Con datos generados al azar, la tipificación y la limpieza nunca fallan."""

import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from agora.limpieza.reglas import limpiar
from agora.perfilado.tipos import tipificar_columna

valor = st.one_of(
    st.none(), st.text(max_size=30),
    st.integers(-10**9, 10**9).map(str),
    st.floats(allow_nan=False, allow_infinity=False, width=32).map(lambda x: f"{x:,.2f}"),
    st.floats(allow_nan=False, allow_infinity=False, width=32).map(
        lambda x: f"{x:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")),
    st.dates().map(lambda d: d.strftime("%d/%m/%Y")),
    st.dates().map(lambda d: d.isoformat()),
    st.sampled_from(["N/A", "-", "sin dato", "$ 1.200", "(3.400)", "15 %", "Sí", "no"]),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(valor, min_size=1, max_size=40))
def test_tipificar_y_limpiar_nunca_falla(valores):
    serie = pd.Series(valores, dtype=object)
    perfil = tipificar_columna(serie, "columna", "Columna")
    resultado = limpiar(pd.DataFrame({"columna": serie}), [perfil])
    assert len(resultado.datos) <= len(valores)
