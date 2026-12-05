import numpy as np
from scipy.optimize import least_squares

from .cleaning import clean
from .physics import Parameters, estimate


def error_stats(predicted, measured, dt) -> dict | None:
    if len(measured) == 0:
        return None
    delta = predicted - measured
    work = np.dot(measured, dt)
    return {"seconds": float(dt.sum()), "mae_w": float(np.average(abs(delta), weights=dt)),
            "rmse_w": float(np.sqrt(np.average(delta**2, weights=dt))),
            "bias_w": float(np.average(delta, weights=dt)),
            "work_error_kj": float(np.dot(delta, dt) / 1000),
            "work_error_pct": float(100 * np.dot(delta, dt) / work) if work > 0 else None}


def design(recording, p: Parameters) -> tuple:
    line = clean(recording)
    result, state = estimate(line, p)
    v = (state["speed"][1:] + state["speed"][:-1]) / 2
    raw = result["measured"]
    mask = (np.isfinite(result["estimated"]) & np.isfinite(raw) & (raw > 0) &
            (v >= 2) & (abs(result["acceleration"]) < 130))
    constants = (result["gravity"] + result["acceleration"])[mask] / p.drivetrain
    matrix = np.column_stack((result["aero"][mask] / (p.cda * p.drivetrain),
                              result["rolling"][mask] / (p.crr * p.drivetrain)))
    return (matrix, constants, raw[mask], line.dt[mask], v[mask],
            result["sin_grade"][mask], np.flatnonzero(mask), np.tile([p.cda, p.crr], (int(mask.sum()), 1)))


def calibrate(calibration: list[tuple], validation: list[tuple], parameters: list[str],
              robust: bool) -> dict:
    cols = [("cda", "crr").index(key) for key in parameters]
    fixed = [index for index in (0, 1) if index not in cols]

    def fixed_terms(items):
        return np.concatenate([
            (row[0][:, fixed] * row[7][:, fixed]).sum(axis=1) for row in items
        ])
    rows = [np.concatenate([item[i] for item in calibration], axis=0) for i in range(6)]
    matrix, constants, measured, dt, speed, _ = rows
    if dt.sum() < 120 or np.ptp(speed) < 3:
        raise ValueError("Se necesitan al menos 120 s de potencia medida útil y variedad de velocidades.")
    starting = np.array([.32, .004])
    scaled = matrix[:, cols] * starting[cols]
    if np.linalg.matrix_rank(scaled) != len(cols) or np.linalg.cond(scaled) > 50:
        raise ValueError("Los archivos no permiten identificar los parámetros seleccionados.")
    scale = np.sqrt(dt)
    target = measured - constants - fixed_terms(calibration)

    def residual(params):
        return ((scaled @ params) - target) * scale

    limits = np.array([[.08, .001], [.9, .035]])[:, cols] / starting[cols]
    fit = least_squares(residual, np.ones(len(cols)), bounds=tuple(limits),
                        loss="soft_l1" if robust else "linear", f_scale=25)
    if not fit.success:
        raise ValueError("El ajuste no convergió.")
    values = starting.copy()
    values[cols] *= fit.x

    def errors(items):
        matrix, base, actual, dt, speed, grade = [
            np.concatenate([item[i] for item in items], axis=0) for i in range(6)]
        predicted = np.maximum(0, matrix[:, cols] @ values[cols] + base + fixed_terms(items))
        report = error_stats(predicted, actual, dt)
        if not report:
            return None
        report["terrain"] = {label: error_stats(predicted[mask], actual[mask], dt[mask])
                             for label, mask in (("Subida", grade > .015), ("Llano", abs(grade) <= .015),
                                                 ("Bajada", grade < -.015))}
        report["speed"] = {label: error_stats(predicted[mask], actual[mask], dt[mask])
                            for label, mask in (("< 18 km/h", speed < 5),
                                                ("18–36 km/h", (speed >= 5) & (speed < 10)),
                                                (">= 36 km/h", speed >= 10))}
        widths = {"30–59 s": (30, 60), "60–299 s": (60, 300), ">= 300 s": (300, np.inf)}
        grouped = {label: ([], [], []) for label in widths}
        for row in items:
            m, base_i, actual_i, dt_i, _, _, indexes, *_ = row
            base_i = base_i + fixed_terms([row])
            cuts = np.flatnonzero(np.diff(indexes) > 1) + 1
            for segment in np.split(np.arange(len(indexes)), cuts):
                seconds = dt_i[segment].sum()
                for label, (low, high) in widths.items():
                    if low <= seconds < high:
                        weights = dt_i[segment]
                        p = np.maximum(0, m[segment][:, cols] @ values[cols] + base_i[segment])
                        for collection, value in zip(grouped[label], (np.average(p, weights=weights),
                                                     np.average(actual_i[segment], weights=weights), seconds)):
                            collection.append(value)
        report["duration"] = {key: error_stats(*map(np.asarray, values)) for key, values in grouped.items()}
        return report

    validated = errors(validation)
    if not validated or validated["seconds"] < 60:
        raise ValueError("La validación independiente debe aportar al menos 60 s de potencia medida útil.")
    return {"parameters": dict(zip(parameters, values[cols].tolist())), "robust": robust,
            "calibration": errors(calibration), "validation": validated}
