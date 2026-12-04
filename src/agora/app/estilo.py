"""Estilo visual de la interfaz: tema oscuro minimalista con acentos cian y violeta.

Solo afecta la pantalla. El informe descargable (HTML/Markdown) conserva su
estilo claro para imprimir.
"""

from __future__ import annotations

import html

import plotly.graph_objects as go

# Superficies y tinta
FONDO = "#070B14"
SUPERFICIE = "#0E1424"
BORDE = "rgba(148, 163, 184, 0.14)"
TINTA = "#E6EDF7"
TINTA_2 = "#9AA6BC"
TINTA_3 = "#66728A"
CIAN = "#22D3EE"
VIOLETA = "#A78BFA"

# Serie única (sola en el gráfico) y paleta categórica validada para fondo oscuro
# (banda de luminosidad, separación para daltonismo y contraste contra #0E1424).
COLOR_UNICO = "#22B8D6"
PALETA_OSCURA = ["#0891B2", "#8B5CF6", "#D97706", "#DB2777", "#3B82F6", "#059669"]

CSS = f"""
<style>
:root {{
  --fondo: {FONDO}; --superficie: {SUPERFICIE}; --borde: {BORDE};
  --tinta: {TINTA}; --tinta-2: {TINTA_2}; --tinta-3: {TINTA_3};
  --cian: {CIAN}; --violeta: {VIOLETA};
  --degradado: linear-gradient(100deg, {CIAN} 0%, {VIOLETA} 100%);
}}

/* Fondo con dos halos suaves */
.stApp {{
  background:
    radial-gradient(900px 500px at 8% -10%, rgba(34, 211, 238, 0.10), transparent 60%),
    radial-gradient(800px 500px at 100% 0%, rgba(167, 139, 250, 0.10), transparent 60%),
    var(--fondo);
}}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ max-width: 1080px; padding-top: 2.5rem; padding-bottom: 5rem; }}

/* Tipografía */
h1, h2, h3, h4 {{ letter-spacing: -0.02em; }}
p, li {{ color: var(--tinta); line-height: 1.7; }}
[data-testid="stCaptionContainer"] p {{ color: var(--tinta-3); }}

/* Encabezado */
.hero {{ display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem;
        margin-bottom: 2.25rem; flex-wrap: wrap; }}
.marca {{ font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 2.6rem;
          line-height: 1; letter-spacing: -0.04em; background: var(--degradado);
          -webkit-background-clip: text; background-clip: text; color: transparent; }}
.lema {{ color: var(--tinta-2); font-size: 1.05rem; margin-top: .55rem; }}
.estado-ia {{ display: inline-flex; align-items: center; gap: .5rem; font-size: .82rem;
              color: var(--tinta-2); border: 1px solid var(--borde); border-radius: 999px;
              padding: .35rem .85rem; background: rgba(255, 255, 255, 0.02); }}
.punto {{ width: 7px; height: 7px; border-radius: 50%; background: var(--tinta-3); }}
.punto.on {{ background: var(--cian); box-shadow: 0 0 10px var(--cian); }}

/* Etiqueta pequeña sobre un bloque */
.rotulo {{ color: var(--tinta-2); font-size: .9rem; font-weight: 500; margin: 1.4rem 0 .5rem; }}

/* Zona de carga */
[data-testid="stFileUploaderDropzone"] {{
  background: rgba(255, 255, 255, 0.02); border: 1px dashed rgba(34, 211, 238, 0.35);
  border-radius: 16px; padding: 1.6rem;
}}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: var(--cian); }}

/* Botón principal con degradado */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background: var(--degradado); border: 0; box-shadow: 0 6px 24px -8px rgba(34, 211, 238, 0.55);
}}
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primaryFormSubmit"] p {{
  color: #06101C; font-weight: 600; }}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {{
  filter: brightness(1.08); }}
[data-testid="stBaseButton-primary"]:disabled {{ background: rgba(255, 255, 255, 0.05); box-shadow: none; }}
[data-testid="stBaseButton-primary"]:disabled p {{ color: var(--tinta-3); }}
[data-testid="stBaseButton-secondary"] {{ background: rgba(255, 255, 255, 0.02); border-color: var(--borde); }}
[data-testid="stBaseButton-secondary"]:hover {{ border-color: var(--cian); }}

/* Tres ideas antes de empezar */
.ideas {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 1px; margin-top: 2.5rem;
          border: 1px solid var(--borde); border-radius: 16px; overflow: hidden; background: var(--borde); }}
.idea {{ background: var(--fondo); padding: 1.3rem 1.4rem; }}
.idea b {{ display: block; font-family: 'Space Grotesk', sans-serif; font-size: 1.05rem;
           color: var(--tinta); margin-bottom: .35rem; }}
.idea span {{ color: var(--tinta-2); font-size: .92rem; line-height: 1.55; }}
@media (max-width: 760px) {{ .ideas {{ grid-template-columns: 1fr; }} }}

/* Indicadores */
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 1px;
         border: 1px solid var(--borde); border-radius: 16px; overflow: hidden;
         background: var(--borde); margin: 1.5rem 0 2rem; }}
.kpi {{ background: rgba(14, 20, 36, 0.92); padding: 1.1rem 1.3rem; }}
.kpi .v {{ font-family: 'Space Grotesk', sans-serif; font-size: 1.7rem; font-weight: 600;
           color: var(--tinta); letter-spacing: -0.02em; white-space: nowrap; overflow: hidden;
           text-overflow: ellipsis; }}
.kpi .e {{ color: var(--tinta-2); font-size: .85rem; margin-top: .15rem; }}
.kpi .v.largo {{ font-size: 1.2rem; line-height: 1.35; white-space: normal; padding-top: .25rem; }}
.kpi.destacado .v {{ background: var(--degradado); -webkit-background-clip: text; background-clip: text;
                     color: transparent; }}

/* Pestañas tipo píldora */
.stTabs [role="tablist"] {{ gap: .25rem; flex-wrap: wrap; width: fit-content; max-width: 100%;
  background: rgba(255, 255, 255, 0.025); border: 1px solid var(--borde); border-radius: 999px;
  padding: .3rem; box-shadow: none; }}
.stTabs [role="tablist"]::after, .stTabs [role="tablist"]::before {{ display: none; }}
.stTabs [data-testid="stTab"] {{ height: auto; padding: .45rem 1.05rem; border-radius: 999px;
  background: transparent; border: 0; transition: background .15s ease; }}
.stTabs [data-testid="stTab"] p {{ font-size: .9rem; font-weight: 500; color: var(--tinta-2); }}
.stTabs [data-testid="stTab"]:hover p {{ color: var(--tinta); }}
.stTabs [data-testid="stTab"][aria-selected="true"] {{ background: rgba(34, 211, 238, 0.14); }}
.stTabs [data-testid="stTab"][aria-selected="true"] p {{ color: var(--tinta); }}
.stTabs .react-aria-SelectionIndicator {{ display: none; }}
.stTabs [data-testid="stTabPanel"] {{ padding-top: 2rem; }}

/* Informe */
.titulo-informe {{ font-family: 'Space Grotesk', sans-serif; font-size: 1.9rem; font-weight: 600;
                   letter-spacing: -0.03em; line-height: 1.2; margin: .5rem 0 -1rem; color: var(--tinta); }}
.seccion {{ display: flex; align-items: baseline; gap: .8rem; margin: 2.8rem 0 1rem;
            padding-top: 1.4rem; border-top: 1px solid var(--borde); }}
.seccion .n {{ font-family: 'Space Grotesk', sans-serif; font-size: .85rem; font-weight: 600;
               background: var(--degradado); -webkit-background-clip: text; background-clip: text;
               color: transparent; min-width: 1.6rem; }}
.seccion .t {{ font-family: 'Space Grotesk', sans-serif; font-size: 1.3rem; font-weight: 600;
               color: var(--tinta); letter-spacing: -0.02em; }}
.lectura p, .lectura li {{ max-width: 72ch; }}
.resumen {{ font-size: 1.12rem; line-height: 1.75; color: var(--tinta); padding: 1.3rem 1.5rem;
            border-radius: 14px; background: rgba(34, 211, 238, 0.05);
            border: 1px solid rgba(34, 211, 238, 0.18); max-width: 80ch; }}
.ficha {{ display: grid; grid-template-columns: 200px 1fr; gap: .55rem 1.5rem; font-size: .95rem; }}
.ficha b {{ color: var(--tinta-3); font-weight: 500; }}
.ficha span {{ color: var(--tinta); }}
.recs {{ display: grid; gap: .6rem; margin: .4rem 0 1.2rem; }}
.rec {{ display: grid; grid-template-columns: 6.5rem 1fr; gap: 1rem; align-items: baseline;
        padding: .85rem 1rem; border: 1px solid var(--borde); border-radius: 12px;
        background: rgba(255, 255, 255, 0.015); color: var(--tinta); line-height: 1.6; }}
.prioridad {{ font-size: .75rem; font-weight: 600; border-radius: 999px; padding: .15rem .6rem;
              text-align: center; white-space: nowrap; }}
.p-alta {{ color: #FDA4AF; background: rgba(225, 29, 72, 0.14); }}
.p-media {{ color: #FCD34D; background: rgba(217, 119, 6, 0.14); }}
.p-baja {{ color: var(--tinta-2); background: rgba(148, 163, 184, 0.12); }}
.titulo-bloque {{ font-family: 'Space Grotesk', sans-serif; font-size: 1.2rem; font-weight: 600;
  color: var(--tinta); margin: 2.5rem 0 .2rem; padding-top: 1.4rem; border-top: 1px solid var(--borde); }}
.subrotulo {{ color: var(--tinta-2); font-weight: 500; margin: 1.2rem 0 .2rem; }}
.cita {{ font-size: .7em; background: rgba(34, 211, 238, 0.12); color: var(--cian); border-radius: 4px;
         padding: 0 4px; margin-left: 2px; cursor: help; white-space: nowrap; vertical-align: super; }}
.preguntas {{ display: grid; gap: .5rem; }}
.preguntas div {{ padding: .75rem 1rem; border-left: 2px solid var(--violeta); color: var(--tinta);
                  background: rgba(167, 139, 250, 0.05); border-radius: 0 10px 10px 0; }}

/* El componente invisible que fija el idioma no ocupa espacio */
.stElementContainer:has(iframe[height="0"]) {{ display: none; }}

/* Bloques nativos */
[data-testid="stExpander"] details {{ border: 1px solid var(--borde); border-radius: 14px;
                                       background: rgba(255, 255, 255, 0.015); }}
[data-testid="stPlotlyChart"] {{ border: 1px solid var(--borde); border-radius: 16px; padding: .5rem;
                                  background: rgba(14, 20, 36, 0.6); }}
[data-testid="stMetric"] {{ border: 1px solid var(--borde); border-radius: 14px; padding: .9rem 1.1rem;
                             background: rgba(14, 20, 36, 0.6); }}
[data-testid="stChatMessage"] {{ background: rgba(255, 255, 255, 0.02); border: 1px solid var(--borde);
                                  border-radius: 14px; }}
[data-testid="stSidebar"] {{ background: #0A0F1C; border-right: 1px solid var(--borde); }}
hr {{ border-color: var(--borde) !important; }}
</style>
"""


SIN_TRADUCIR = """<script>
const d = window.parent.document;
d.documentElement.lang = "es";
d.documentElement.setAttribute("translate", "no");
d.documentElement.classList.add("notranslate");
if (!d.querySelector('meta[name="google"]')) {
  const m = d.createElement("meta"); m.name = "google"; m.content = "notranslate"; d.head.appendChild(m);
}
</script>"""


def hero(ia_lista: bool) -> str:
    punto = "on" if ia_lista else ""
    estado = "IA conectada" if ia_lista else "Sin IA · solo cálculos"
    return (
        '<div class="hero"><div><div class="marca">ágora</div>'
        '<div class="lema">Entiende tus datos en minutos. Cada cifra, comprobada.</div></div>'
        f'<div class="estado-ia"><span class="punto {punto}"></span>{estado}</div></div>'
    )


IDEAS = (
    '<div class="ideas">'
    '<div class="idea"><b>Lee cualquier archivo</b><span>Excel, CSV o JSON, aunque venga con títulos, '
    'totales o fechas mezcladas.</span></div>'
    '<div class="idea"><b>Cuatro agentes de IA</b><span>Revisan la calidad, buscan lo importante, '
    'lo explican y escriben el informe.</span></div>'
    '<div class="idea"><b>Cifras verificadas</b><span>Python calcula, la IA interpreta y un '
    'verificador corrige cualquier número inventado.</span></div>'
    '</div>'
)


def rotulo(texto: str) -> str:
    return f'<div class="rotulo">{html.escape(texto)}</div>'


def kpis(tarjetas) -> str:
    """Fila de indicadores; el primero va destacado."""
    celdas = []
    for i, (dato, _) in enumerate(tarjetas):
        clase = "kpi destacado" if i == 0 else "kpi"
        ayuda = html.escape(dato.ayuda or "", quote=True)
        largo = " largo" if len(dato.valor) > 13 else ""
        celdas.append(f'<div class="{clase}" title="{ayuda}"><div class="v{largo}">{html.escape(dato.valor)}</div>'
                      f'<div class="e">{html.escape(dato.etiqueta)}</div></div>')
    return f'<div class="kpis">{"".join(celdas)}</div>'


def seccion(numero: int, titulo: str) -> str:
    return (f'<div class="seccion"><span class="n">{numero:02d}</span>'
            f'<span class="t">{html.escape(titulo)}</span></div>')


def neon(figura: go.Figure) -> go.Figure:
    """Copia de la figura con el tema oscuro de la interfaz (sin tocar la original)."""
    fig = go.Figure(figura)
    unico = len(fig.data) == 1
    for i, traza in enumerate(fig.data):
        color = COLOR_UNICO if unico else PALETA_OSCURA[i % len(PALETA_OSCURA)]
        tipo = traza.type
        if tipo in {"bar", "histogram", "box"}:
            marcador = traza.marker.color
            if isinstance(marcador, (list, tuple)):  # un color por barra (escenarios)
                traza.marker.color = [COLOR_UNICO if j == 0 else PALETA_OSCURA[j % len(PALETA_OSCURA)]
                                      for j in range(len(marcador))]
            else:
                traza.marker.color = color
            traza.marker.line = {"width": 0}
        elif tipo == "scatter":
            traza.line.color = color
            traza.marker.color = color
        elif tipo == "heatmap":
            traza.colorscale = [[0, "#0E1424"], [0.5, "#155E75"], [1, CIAN]]
    titulo = fig.layout.title.text or ""
    margen_sup = 56
    if len(titulo) > 46 and "<br>" not in titulo:
        corte = titulo.rfind(" ", 0, 46)
        corte = corte if corte > 0 else 46
        titulo = titulo[:corte] + "<br>" + titulo[corte:].strip()
        margen_sup = 78
    histograma = any(t.type == "histogram" for t in fig.data)
    fig.update_layout(
        template="plotly_dark", title_text=titulo,
        margin={"l": 56, "r": 20, "t": margen_sup, "b": 48}, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, sans-serif", "color": TINTA_2, "size": 12},
        title={"font": {"family": "Space Grotesk, sans-serif", "size": 15, "color": TINTA}, "x": 0.01},
        legend={"bgcolor": "rgba(0,0,0,0)", "font": {"color": TINTA_2}},
        hoverlabel={"bgcolor": SUPERFICIE, "bordercolor": CIAN, "font": {"color": TINTA}},
        bargap=0.06 if histograma else 0.35,
    )
    fig.update_xaxes(gridcolor="rgba(148,163,184,0.08)", zerolinecolor="rgba(148,163,184,0.2)",
                     linecolor="rgba(148,163,184,0.2)", title_font={"color": TINTA_3})
    fig.update_yaxes(gridcolor="rgba(148,163,184,0.08)", zerolinecolor="rgba(148,163,184,0.2)",
                     linecolor="rgba(148,163,184,0.2)", title_font={"color": TINTA_3})
    return fig
