# ComputeX

Simulador de pricing para un host chico de GPUs (H100 SXM): compara precio
fijo contra precio adaptativo sobre las mismas solicitudes simuladas, con una
pantalla web que muestra los resultados.

> **Aviso:** la demanda es simulada. Los datos actuales de la web son de
> relleno (placeholder) mientras el simulador está pendiente.

## Cómo correr

```bash
python -m computex build          # escribe web/data.js
python -m computex build --seed 7 # igual, con otra semilla
```

Después abrí `web/index.html` con doble click en el navegador (no necesita
servidor).

Para correr los tests:

```bash
pytest
```

## Estructura

- `computex/` — paquete Python (config, modelos, stubs del simulador, reporte)
- `web/` — pantalla estática (HTML, CSS, JS vanilla)
- `tests/` — tests (smoke + pendientes)

## Estado

TODO: describir el algoritmo de pricing adaptativo.
TODO: describir el generador de demanda.
TODO: documentar la lógica de reservas y no-solapamiento.
TODO: sección de resultados y gráficos.
