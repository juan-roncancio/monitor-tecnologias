"""
Configuración del monitor de tecnologías de generación.

Estado de cada métrica:
  CONFIRMADO -> aparece literalmente en un notebook oficial de github.com/EquipoAnaliticaXM/API_XM
  PLAUSIBLE  -> existe en el listado oficial (pydataxm/metricasAPI.json) pero sin ejemplo
                con la forma de las columnas. scripts/verificar_fuentes.py lo valida en vivo.
"""

# --- Tecnologías: orden, nombre y color ----------------------------------------
TECNOLOGIAS = ["hidro", "solar", "viento", "carbon", "gas", "biomasa", "liquidos", "otros"]

NOMBRES = {
    "hidro": "Hidro", "solar": "Solar", "viento": "Viento", "carbon": "Carbón",
    "gas": "Gas", "biomasa": "Biomasa", "liquidos": "Líquidos", "otros": "Otros",
}

COLORES = {
    "hidro": "#1C75BC",
    "solar": "#FFC843",
    "viento": "#92278F",
    "carbon": "#333333",
    "gas": "#EF4136",
    "biomasa": "#47B978",
    "liquidos": "#F7941D",
    "otros": "#00A79D",
}

RENOVABLES = {"hidro", "solar", "viento", "biomasa"}

# --- Clasificación de cada planta ---------------------------------------------
# Se compara contra Values_EnerSource y Values_Type de ListadoRecursos (sin tildes,
# mayúsculas). Gana la PRIMERA regla que coincida, por eso el orden importa:
#  - BIOGAS va antes que GAS (es biomasa).
#  - GLP va antes que GAS (es un líquido, no gas natural).
#  - GAS va antes que JET/ACPM, así "MEZCLA GAS - JET-A1" queda como gas.
REGLAS = [
    ("biomasa", ("BAGAZO", "BIOMASA", "BIOGAS", "RESIDUO", "CASCARILLA", "MADERA", "PALMA")),
    ("solar", ("SOLAR",)),
    ("viento", ("VIENTO", "EOLIC")),
    ("hidro", ("AGUA", "HIDRAULIC")),
    ("carbon", ("CARBON",)),
    ("liquidos", ("GLP",)),
    ("gas", ("GAS",)),
    ("liquidos", ("ACPM", "COMBUSTOLEO", "DIESEL", "JET", "FUEL", "QUEROSENE",
                  "KEROSENE", "CRUDO", "LIQUIDO", "FUELOIL")),
]

# --- Métricas SINERGOX (pydataxm.ReadDB) --------------------------------------
METRICAS = {
    "listado": {"metric_id": "ListadoRecursos", "entity": "Sistema", "estado": "CONFIRMADO"},
    "generacion": {"metric_id": "Gene", "entity": "Recurso", "estado": "CONFIRMADO",
                   "obligatoria": True},
    "capacidad": {"metric_id": "CapEfecNeta", "entity": "Recurso", "estado": "CONFIRMADO",
                  "obligatoria": False},
    # Emisiones en masa: una fila por planta y combustible (Values_Name = recurso,
    # Values_code = combustible), toneladas. Ojo: EmisionesCO2Eq/Recurso NO es masa,
    # es una intensidad (g CO2e/kWh), por eso no se usa aquí.
    "emisiones_co2": {"metric_id": "EmisionesCO2", "entity": "RecursoComb", "estado": "CONFIRMADO",
                      "obligatoria": False, "gwp": 1},
    "emisiones_ch4": {"metric_id": "EmisionesCH4", "entity": "RecursoComb", "estado": "PLAUSIBLE",
                      "obligatoria": False, "gwp": 28},     # GWP100 IPCC AR5
    "emisiones_n2o": {"metric_id": "EmisionesN2O", "entity": "RecursoComb", "estado": "PLAUSIBLE",
                      "obligatoria": False, "gwp": 265},
    "factor_emision": {"metric_id": "factorEmisionCO2e", "entity": "Sistema",
                       "estado": "PLAUSIBLE", "obligatoria": False},
    "nivel_embalse": {"metric_id": "PorcVoluUtilDiar", "entity": "Sistema",
                      "estado": "PLAUSIBLE", "obligatoria": False},
}

# Unidades. XM no documenta la unidad de todas las métricas en el listado; con "auto"
# el código la deduce por magnitud (ver src/xm.py) y lo deja escrito en el log.
# Cuando verificar_fuentes.py confirme la unidad real, se puede fijar aquí.
UNIDAD_CAPACIDAD = "kW"        # confirmado: CapEfecNeta viene en kW (19900 = 19,9 MW)
# Las emisiones (EmisionesCO2/CH4/N2O por RecursoComb) vienen en toneladas del gas.

# --- Embalse: igual que el proyecto embalses-sin -------------------------------
# Nivel = PorcVoluUtilDiar/Sistema de XM (volumen útil como % de la capacidad útil).
# NEP y NPV = curvas mensuales declaradas en PARATEC, promediadas para el SIN ponderando
# por la energía útil de cada embalse. Ese cálculo ya lo hace embalses-sin; aquí se leen
# sus resultados publicados para que las dos páginas muestren exactamente lo mismo.
EMBALSES_SIN = {
    "referencia_nep_npv": "https://raw.githubusercontent.com/jsroncancio/embalses-sin/main/data/processed/xm_referencia_nep_npv.csv",
    "sistema_diario": "https://raw.githubusercontent.com/jsroncancio/embalses-sin/main/data/processed/xm_sistema_diario.csv",
}
# Respaldo manual si no se puede leer embalses-sin: config/curvas_embalse.csv (fecha, nep, npv).

DIAS_VENTANA_DIARIA = 7
DIAS_TENDENCIA = 90
ANIO_INICIO_HISTORICO = 2000
