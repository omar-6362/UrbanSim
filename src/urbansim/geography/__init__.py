"""Provisional study-area geography for UrbanSim."""

__all__ = ["EntityLocationReference", "SpatialData", "load_south_study_area"]


def __getattr__(name: str):
    if name in __all__:
        from . import spatial_data

        return getattr(spatial_data, name)
    raise AttributeError(name)
