"""Shared validation for the Hub catalog and pinned source navigation."""


class CatalogError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise CatalogError(code, message)


def within(root, relative):
    path = root / relative
    require(path.resolve() == path and path.is_relative_to(root), "CATALOG_INVALID",
            "Expected an in-place package member")
    return path
