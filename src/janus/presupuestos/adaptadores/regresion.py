"""El parecido según una regresión múltiple sobre el logaritmo del precio.

La regresión aprende cuánto cambia el precio con cada variable. La distancia entre dos operaciones es la suma de esos
cambios, variable por variable y sin signo. El precio que estima no se usa ni se muestra.

Es la `regresion` elegida en el repositorio janus-experiments.
"""

from collections.abc import Sequence
from datetime import date

import numpy as np
from sklearn.linear_model import RidgeCV

from ..dominio import Operacion, Variable


class RegresionMultiple:
    def distancias(
        self, buscada: Operacion, candidatas: Sequence[Operacion], variables: Sequence[Variable]
    ) -> list[float]:
        columnas, grupos = [], []
        for variable in variables:
            nuevas = _columnas([o.valor(variable) for o in [*candidatas, buscada]], variable)
            columnas += nuevas
            grupos += [variable] * len(nuevas)
        x, grupos = np.array(columnas, float).T, np.array(grupos)
        # Lo que es igual en todas las candidatas no enseña nada sobre el precio.
        varian = np.ptp(x[:-1], axis=0) > 0
        x, grupos = x[:, varian], grupos[varian]
        if not grupos.size:
            return [0.0] * len(candidatas)
        x = (x - x[:-1].mean(axis=0)) / x[:-1].std(axis=0, ddof=1)
        precios = np.log([float(o.precio) for o in candidatas])
        pesos = RidgeCV(np.logspace(-2, 2, 15)).fit(x[:-1], precios).coef_
        cambios = (x[:-1] - x[-1]) * pesos
        return sum(np.abs(cambios[:, grupos == v].sum(axis=1)) for v in variables).tolist()


def _columnas(valores: list, variable: Variable) -> list[list[float]]:
    if variable is Variable.M2:
        return [[float(np.log(v)) for v in valores]]
    if isinstance(valores[0], date):
        return [[v.toordinal() for v in valores]]
    if isinstance(valores[0], str):
        return [[v == opcion for v in valores] for opcion in sorted(set(valores))]
    return [valores]
