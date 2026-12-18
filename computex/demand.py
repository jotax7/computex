"""Generador de demanda simulada.

PENDIENTE: en este esqueleto solo existe la firma.
"""

from .config import Config
from .models import Request


def generate_requests(config: Config) -> list[Request]:
    """Genera la lista de solicitudes simuladas para un escenario.

    Qué hará cuando se implemente:
    - Devolver una lista de Request determinista para una misma `config.seed`
      (misma semilla => mismas solicitudes, en el mismo orden).
    - Variar la distribución según `config.scenario` ("estable" o "pico").
    - No depender de estado global ni de la hora actual.
    """
    raise NotImplementedError("generate_requests está pendiente de implementar")
