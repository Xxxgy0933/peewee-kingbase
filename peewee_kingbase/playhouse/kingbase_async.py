"""Kingbase async public bases aligned with ``playhouse.pwasyncio``."""

from peewee import MySQLDatabase
from peewee import PostgresqlDatabase
from playhouse.pwasyncio import AsyncDatabaseMixin
from playhouse.pwasyncio import AsyncPgAdapter

from .kingbase_base import DEFAULT_PORT, MYSQL_ONLY_PARAMS


class AsyncKingbaseMySQLBase(AsyncDatabaseMixin, MySQLDatabase):
    """Kingbase common async layer on Peewee MySQL semantics."""

    mysql_compat_version = (8, 0, 0)

    def init(self, database, **kwargs):
        kwargs.setdefault('port', DEFAULT_PORT)
        super(AsyncKingbaseMySQLBase, self).init(database, **kwargs)
        # MySQLDatabase.init() leaves _adapter unset; JSON and binary field
        # hooks read it while models are being defined.
        self._adapter = AsyncPgAdapter()
        for key in MYSQL_ONLY_PARAMS:
            self.connect_params.pop(key, None)

    def get_binary_type(self):
        return bytes

    def _connect(self):
        raise NotImplementedError(
            'Kingbase MySQL connection is not implemented in the skeleton.')

    def _set_server_version(self, conn):
        self.kingbase_server_version = getattr(conn, 'server_version', None)
        self.server_version = self.mysql_compat_version


class AsyncKingbasePostgresqlBase(AsyncDatabaseMixin, PostgresqlDatabase):
    """Kingbase common async layer on Peewee PostgreSQL semantics."""

    # PostgresqlDatabase.init() picks one of these slots, so both must map to
    # the async adapter instead of the psycopg2 one.
    psycopg2_adapter = psycopg3_adapter = AsyncPgAdapter

    def init(self, database, **kwargs):
        kwargs.setdefault('port', DEFAULT_PORT)
        super(AsyncKingbasePostgresqlBase, self).init(database, **kwargs)

    def get_binary_type(self):
        return bytes

    def _connect(self):
        raise NotImplementedError(
            'Kingbase PostgreSQL-wire connection is not implemented in the '
            'skeleton.')

    def _set_server_version(self, conn):
        self.kingbase_server_version = getattr(conn, 'server_version', None)
        super(AsyncKingbasePostgresqlBase, self)._set_server_version(conn)


__all__ = [
    'AsyncKingbaseMySQLBase',
    'AsyncKingbasePostgresqlBase',
]
