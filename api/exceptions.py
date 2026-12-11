"""Errors that cross the boundary between layers."""


class DatabaseUnavailableError(Exception):
    """The database could not be reached or did not answer."""
