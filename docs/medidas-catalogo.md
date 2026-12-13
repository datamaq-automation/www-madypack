# Medidas del catálogo: ancho real y peso por bolsa

Estado (29/11/2026). El ancho real de cada medida está en la tabla `_ANCHO_REAL_MM`
(`backend/src/presupuestador/costeo/application/costo_de_combinacion.py`). El texto público de la medida es el del
catálogo (`backend/src/domain/catalogo/value_objects.py`).

| Medida (texto público) | Ancho real | Peso por bolsa, papel kraft 100 g | Estado del dato |
|---|---|---|---|
| 12,5 x 8 x 40 cm | 125 mm | 0,02024 kg | **calculado, sin pesar** (hoja «medidas y pesos» de la planilla de producción) |

Notas:

- Las medidas de la misma tabla de ancho real («12,5 x 8 x 19/26/40/41 cm») tienen el mismo ancho de bobina de
  máquina: el ancho de bobina lo calcula `domain/catalogo/services.py`, no se carga aparte.
- Los pesos de las demás medidas no están cargados en el repo. El costeo calcula el papel desde la geometría
  (`presupuestador/costeo/dominio/papel.py`), así que no depende de este cuadro.
- Ningún cliente ni precio de la planilla entra en este archivo.
