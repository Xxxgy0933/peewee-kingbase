"""Kingbase reflection hierarchy aligned with Peewee's reflection module.

This module defines the independent plugin class boundary. Catalog queries and
the full Kingbase type map are migrated into these classes in later phases.
"""

from peewee import Proxy
from playhouse.reflection import Introspector
from playhouse.reflection import Metadata
from playhouse.reflection import PostgresqlMetadata


class KingbaseMetadata(Metadata):
    """Shared Kingbase metadata behavior based on Peewee Metadata."""

    mode_name = None

    def normalized_schema(self, schema=None):
        normalizer = getattr(self.database, '_normalize_schema_name', None)
        return normalizer(schema) if normalizer else schema


class KingbasePostgresqlMetadata(KingbaseMetadata, PostgresqlMetadata):
    """Kingbase common layer for PostgreSQL catalog semantics."""


class KingbaseMySQLMetadata(KingbasePostgresqlMetadata):
    """MySQL mode also reads the PostgreSQL catalog over the wire."""

    mode_name = 'mysql'


class KingbaseSQLServerMetadata(KingbasePostgresqlMetadata):
    """SQLServer metadata on the Kingbase PostgreSQL metadata base."""

    mode_name = 'sqlserver'


class KingbaseOracleMetadata(KingbasePostgresqlMetadata):
    """Oracle-mode metadata on the Kingbase PostgreSQL metadata base."""

    mode_name = 'oracle'


class KingbaseIntrospector(Introspector):
    """Select new plugin metadata without changing Peewee globals."""

    def __init__(self, metadata, schema=None, field_overrides=None):
        super(KingbaseIntrospector, self).__init__(metadata, schema=schema)
        self.field_overrides = dict(field_overrides or {})

    @classmethod
    def from_database(cls, database, schema=None, field_overrides=None):
        if isinstance(database, Proxy):
            if database.obj is None:
                raise ValueError('Cannot introspect an uninitialized Proxy.')
            database = database.obj
        mode = getattr(database, 'mode_name', None)
        metadata_class = {
            'mysql': KingbaseMySQLMetadata,
            'oracle': KingbaseOracleMetadata,
            'sqlserver': KingbaseSQLServerMetadata,
        }.get(mode)
        if metadata_class is None:
            raise ValueError('Unsupported Kingbase database for introspection')
        return cls(metadata_class(database), schema=schema,
                   field_overrides=field_overrides)

    def get_additional_imports(self):
        return (super(KingbaseIntrospector, self).get_additional_imports() +
                '\nfrom peewee_kingbase import *')

    def introspect(self, table_names=None, literal_column_names=False,
                   include_views=False, snake_case=True):
        database = super(KingbaseIntrospector, self).introspect(
            table_names=table_names,
            literal_column_names=literal_column_names,
            include_views=include_views,
            snake_case=snake_case)
        for (table, column), field_class in self.field_overrides.items():
            if table_names is not None and table not in table_names:
                continue
            if table not in database.columns:
                raise ValueError('Unknown reflected table %s' % table)
            if column not in database.columns[table]:
                raise ValueError('Unknown reflected column %s.%s' %
                                 (table, column))
            reflected = database.columns[table][column]
            if reflected.is_foreign_key():
                raise ValueError('Cannot override foreign-key column %s.%s' %
                                 (table, column))
            reflected.field_class = field_class
            reflected.extra_parameters = None
        return database


def introspect(database, schema=None, field_overrides=None):
    return KingbaseIntrospector.from_database(
        database, schema=schema, field_overrides=field_overrides).introspect()


def generate_models(database, schema=None, **options):
    return KingbaseIntrospector.from_database(
        database, schema=schema,
        field_overrides=options.pop('field_overrides', None)).generate_models(
            **options)


__all__ = [
    'KingbaseMetadata', 'KingbaseIntrospector',
    'KingbaseMySQLMetadata', 'KingbaseOracleMetadata',
    'KingbasePostgresqlMetadata', 'KingbaseSQLServerMetadata',
    'generate_models', 'introspect']
