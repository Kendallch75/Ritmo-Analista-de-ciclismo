"""Experimental conversion between two load scales using paired activities."""
import numpy as np
from scipy.optimize import least_squares


def fit_load_conversion(pairs: list[tuple[float, float]]) -> dict:
    if len(pairs) < 12:
        raise ValueError("Se necesitan al menos 12 sesiones con ambos métodos de carga.")
    measured = np.asarray(pairs, dtype=float)
    split = max(8, int(len(measured) * .75))
    train, validation = measured[:split], measured[split:]
    if len(validation) < 3 or np.ptp(train[:, 0]) <= 0 or np.ptp(train[:, 1]) <= 0:
        raise ValueError("Se necesitan cargas variadas y al menos tres sesiones para validar.")
    x, y = train.T
    x_scale, y_scale = np.max(x), np.max(y)
    fit = least_squares(lambda coefficient: coefficient[0] * (x / x_scale) - y / y_scale,
                        [1.0], bounds=([0], [np.inf]), loss="soft_l1", f_scale=.1)
    slope = float(fit.x[0] * y_scale / x_scale)
    if not fit.success or slope <= 0:
        raise ValueError("La conversión individual no convergió.")
    delta = slope * validation[:, 0] - validation[:, 1]
    return {"factor": slope, "train_count": len(train), "validation_count": len(validation),
            "validation_mae": float(np.mean(abs(delta))),
            "validation_rmse": float(np.sqrt(np.mean(delta**2))),
            "validation_bias": float(np.mean(delta)), "experimental": True}
