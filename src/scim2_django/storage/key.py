from typing import Any

from django.db import models
from django.db.models import Func
from django.db.models.functions import Collate
from django.db.models.functions import Lower
from django.utils.deconstruct import deconstructible

_MARIADB_VERSION = (10, 10)
"""The first version of MariaDB with the uca1400 collations."""


@deconstructible(path="scim2_django.storage.ComparisonKey")
class ComparisonKey(Func):
    """A string field in the form the storage compares it, ignoring the case.

    Give it to a unique :class:`~django.db.models.GeneratedField`, so that the
    database refuses two values that filters find equal, such as ``Alice``
    and ``alice``:

    .. code-block:: python

        user_name_key = models.GeneratedField(
            expression=ComparisonKey("user_name"),
            output_field=models.TextField(),
            db_persist=True,
            unique=True,
        )

    For a model the project cannot change, such as the user model of
    :mod:`django.contrib.auth`, give it to a
    :class:`~django.db.models.UniqueConstraint` that a migration adds, as
    :doc:`how-to/serve-the-users-of-django` tells.

    PostgreSQL and MariaDB compute the form the filters compare. On MariaDB,
    the unique index compares with the collation of the column, which may
    also ignore the accents. SQLite and the other databases use their
    ``lower()``, which only lowers ASCII letters on SQLite: ``Élise`` and
    ``élise`` are then two values.

    :param field: The name of the field.
    """

    arity = 1
    output_field = models.TextField()

    def __init__(self, field: Any) -> None:
        super().__init__(field)

    def as_sql(  # type: ignore[override]
        self, compiler: Any, connection: Any, **extra_context: Any
    ) -> Any:
        (expression,) = self.get_source_expressions()
        form = _FORMS.get(_vendor(connection))
        key = Lower(expression) if form is None else form(expression, True)
        return compiler.compile(key.resolve_expression(compiler.query))


def _postgresql_form(expression: Any, casefolded: bool) -> Any:
    """Return a string expression of PostgreSQL normalized to NFC, lowered if the attribute ignores the case, under the C collation.

    The lower() of PostgreSQL follows the locale of the database, so the
    comparison approaches the default comparison key without reaching it. The
    C collation orders the strings by code point.
    """
    normalized = _normalize(expression)
    if casefolded:
        normalized = _normalize(Lower(normalized))

    return Collate(normalized, "C")


def _mariadb_form(expression: Any, casefolded: bool) -> Any:
    """Return a string expression of MariaDB in UTF-8, lowered if the attribute ignores the case, under the binary collation.

    The comparison does not depend on the collation of the column. MariaDB
    cannot normalize a string to NFC, so a stored string in another form does
    not match its NFC form. lower() follows the case tables of Unicode under
    an uca1400 collation only. The collations without padding keep the
    trailing spaces.
    """
    if not casefolded:
        return _mariadb_exact(expression)

    lowered = Lower(Collate(_utf8mb4(expression), "utf8mb4_uca1400_nopad_as_cs"))
    return Collate(lowered, "utf8mb4_nopad_bin")


def _mariadb_exact(expression: Any) -> Any:
    """Return a string expression of MariaDB in UTF-8, under the binary collation without padding."""
    return Collate(_utf8mb4(expression), "utf8mb4_nopad_bin")


def _normalize(expression: Any) -> Func:
    """Return the NFC form of a string expression, in PostgreSQL."""
    return Func(
        expression,
        template="normalize(%(expressions)s, NFC)",
        output_field=models.TextField(),
    )


def _utf8mb4(expression: Any) -> Func:
    """Convert a string expression to utf8mb4 in MariaDB. The column may use another character set."""
    return Func(
        expression,
        template="CONVERT(%(expressions)s USING utf8mb4)",
        output_field=models.TextField(),
    )


_FORMS = {"postgresql": _postgresql_form, "mariadb": _mariadb_form}
"""How each database that approaches the default comparison key writes a string to compare it, by vendor."""


def _vendor(connection: Any) -> str:
    """Return the name of the database of a connection, telling MariaDB apart from MySQL.

    MariaDB before 10.10 lacks the uca1400 collations, so it is named mysql,
    as a backend that does not tell whether it runs MariaDB.
    """
    if (
        connection.vendor == "mysql"
        and getattr(connection, "mysql_is_mariadb", False)
        and connection.mysql_version >= _MARIADB_VERSION
    ):
        return "mariadb"

    return str(connection.vendor)
