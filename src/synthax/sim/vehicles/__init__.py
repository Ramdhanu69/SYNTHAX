"""Vehicle types that a scene can place in a ``SceneWorld``."""

from .base import Vehicle, make_vehicle, register_vehicle
from .diffdrive import DiffDriveVehicle
from .tyre import tyre_force_step

__all__ = ["DiffDriveVehicle", "Vehicle", "make_vehicle", "register_vehicle", "tyre_force_step"]
