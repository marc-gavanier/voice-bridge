import numpy as np
import numpy.typing as npt

def correlate(
    x1: npt.NDArray[np.float32], x2: npt.NDArray[np.float32], interp: int = 1, phat: bool = False
) -> npt.NDArray[np.float64]: ...
