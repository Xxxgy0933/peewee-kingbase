"""Kingbase extensions built on Peewee's native extension classes.

Peewee supplies ``BaseJSONMethods``, ``MySQLJSONMethods`` and
``PostgresqlJSONMethods`` in ``peewee.py``. This module subclasses those
implementations and overrides only Kingbase-specific behavior.
"""

from collections.abc import Mapping

from peewee import AsIs
from peewee import Case
from peewee import Expression
from peewee import MySQLJSONMethods
from peewee import PostgresqlJSONMethods
from peewee import fn


class KingbaseCursorWrapper(object):
    """Minimal delegation wrapper shared by Kingbase result adapters."""

    def __init__(self, cursor):
        self.cursor = cursor

    def __getattr__(self, attr):
        return getattr(self.cursor, attr)

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

    def fetchmany(self, size=None):
        return self.cursor.fetchmany(size)


class KingbaseMySQLCursorWrapper(KingbaseCursorWrapper):
    """MySQL-mode result wrapper for PostgreSQL-wire descriptions."""

    def __init__(self, cursor, alias_map=None):
        super(KingbaseMySQLCursorWrapper, self).__init__(cursor)
        self.alias_map = alias_map or {}
        self._description = None

    @staticmethod
    def _clone_description_item(item, name):
        if not item:
            return item
        try:
            return tuple([name] + list(item[1:]))
        except Exception:
            return item

    @property
    def description(self):
        if self._description is None:
            description = getattr(self.cursor, 'description', None)
            if not description:
                return description
            patched = []
            for item in description:
                name = item[0]
                if name:
                    mapped = self.alias_map.get(str(name).lower())
                    if mapped:
                        item = self._clone_description_item(item, mapped)
                patched.append(item)
            self._description = tuple(patched)
        return self._description


class KingbaseMySQLJSONMethods(MySQLJSONMethods):
    """MySQL JSON behavior with Kingbase nested-path protection."""

    def set(self, field, keys, value):
        result = super(KingbaseMySQLJSONMethods, self).set(field, keys, value)
        if len(keys) < 2:
            return result
        parent_exists = fn.JSON_CONTAINS_PATH(
            field, 'one', self._path(keys[:-1]))
        return Case(None, ((parent_exists, result),), field)


class KingbaseOracleJSONMethods(PostgresqlJSONMethods):
    """Oracle-mode JSON behavior based on Peewee PostgreSQL JSON methods."""

    def update(self, field, value):
        if not isinstance(value, Mapping):
            return super(KingbaseOracleJSONMethods, self).update(field, value)
        result = field
        for key, item in value.items():
            result = self.set(result, (key,), item)
        return result


class KingbaseSQLServerJSONMethods(PostgresqlJSONMethods):
    """SQLServer-mode JSON overrides on the Kingbase PostgreSQL base."""

    def _path_array(self, keys):
        parts = ['"%s"' % str(key).replace('\\', '\\\\').replace('"', '\\"')
                 for key in keys]
        return AsIs('{%s}' % ','.join(parts), False)

    def has_keys(self, field, keys, key_list):
        return Expression(self.extract(field, keys), '?&',
                          self._path_array(key_list))

    def has_any_keys(self, field, keys, key_list):
        return Expression(self.extract(field, keys), '?|',
                          self._path_array(key_list))


__all__ = [
    'KingbaseCursorWrapper',
    'KingbaseMySQLCursorWrapper',
    'KingbaseMySQLJSONMethods',
    'KingbaseOracleJSONMethods',
    'KingbaseSQLServerJSONMethods',
]
