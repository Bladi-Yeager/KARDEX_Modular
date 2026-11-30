"""Filas de consulta del Kardex 2020. Se conservan el libro, la hoja y la fila de origen."""

EJEMPLOS_KARDEX = (
    {
        "fecha": "2020-01-02", "registro": "Cosecha de hoja fresca",
        "cantidad_kg": 215.9, "referencia": 'Finca 2',
        "libro": "Kardex de Cosechas 2020.xlsx", "hoja": "Planilla cosecha F1", "fila": 9,
    },
    {
        "fecha": "2020-01-03", "registro": "Ingreso al almacén de Chimoré",
        "cantidad_kg": 20.18, "referencia": 'Lote TVH194E',
        "libro": "KARDEX Chimore 2020.xlsx", "hoja": "TVH-20", "fila": 9,
    },
    {
        "fecha": "2020-01-04", "registro": "Ingreso al almacén de Chimoré",
        "cantidad_kg": 19.04, "referencia": 'Lote TVH195E',
        "libro": "KARDEX Chimore 2020.xlsx", "hoja": "TVH-20", "fila": 10,
    },
    {
        "fecha": "2020-05-01", "registro": "Recepción de flor de Jamaica",
        "cantidad_kg": 12.9, "referencia": None,
        "libro": "Kardex de Cosechas 2020.xlsx", "hoja": "RecepHibisco", "fila": 8,
    },
)
