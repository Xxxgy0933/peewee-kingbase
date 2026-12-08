"""Shared plugin contracts, registration and deferred driver loading."""

import importlib

from peewee import ImproperlyConfigured
from peewee import MySQLDatabase
from peewee import PostgresqlDatabase
from peewee import Psycopg2Adapter


_DIALECTS = {}
_SUPPORTED_MODES = ('mysql', 'oracle', 'sqlserver')

DEFAULT_PORT = 54321

# MySQLDatabase.init() adds pymysql-specific parameters rejected by ksycopg2.
MYSQL_ONLY_PARAMS = ('charset', 'sql_mode', 'use_unicode', 'client_flag',
                     'compress', 'interactive')


def register_dialect(dialect):
    """Register a dialect class without importing optional drivers."""
    mode_name = normalize_mode(dialect.mode_name)
    if mode_name in _DIALECTS and _DIALECTS[mode_name] is not dialect:
        raise ValueError('Kingbase dialect already registered: %s' % mode_name)
    _DIALECTS[mode_name] = dialect
    return dialect


def normalize_mode(value):
    if value is None:
        raise ValueError('Kingbase database_mode cannot be empty.')
    mode_name = str(value).strip().lower()
    if mode_name not in _SUPPORTED_MODES:
        raise ValueError('Unsupported Kingbase database_mode: %r' % value)
    return mode_name


def dialect_for(mode):
    mode_name = normalize_mode(mode)
    if mode_name not in _DIALECTS:
        from . import dialects  # noqa: F401  # Register built-in dialects.
    try:
        return _DIALECTS[mode_name]
    except KeyError:
        raise ValueError('Unsupported Kingbase database_mode: %s' % mode)


class BaseKingbaseDialect(object):
    """Metadata contract shared by synchronous and asynchronous dialects."""

    mode_name = None
    default_port = DEFAULT_PORT
    database_class = None
    async_database_class = None


class KingbaseAdapter(Psycopg2Adapter):
    """Deferred ksycopg2 adapter overriding psycopg2-bound hooks."""

    cast_json_case = True

    def __init__(self):
        # Skip Psycopg2Adapter.__init__: it pins json_type at psycopg2's Json.
        super(Psycopg2Adapter, self).__init__()

    @property
    def json_type(self):
        return load_sync_extras().Json

    @property
    def jsonb_type(self):
        return self.json_type

    def check_driver(self):
        load_sync_driver()

    def connect(self, db, **params):
        raise NotImplementedError(
            'Kingbase connection is not implemented in the skeleton.')

    def get_binary_type(self):
        return load_sync_driver().Binary

    def is_connection_usable(self, conn):
        extensions = getattr(load_sync_driver(), 'extensions', None)
        if extensions is None:
            return not getattr(conn, 'closed', False)
        return conn.get_transaction_status() < extensions.TRANSACTION_STATUS_INERROR


class KingbaseMySQLDatabaseBase(MySQLDatabase):
    """Kingbase common layer on Peewee's MySQL database base."""

    mysql_compat_version = (8, 0, 0)

    def init(self, database, isolation_level=None, encoding=None, **kwargs):
        self._encoding = encoding
        self._adapter = KingbaseAdapter()
        self._isolation_level = self._adapter.isolation_level_int(
            isolation_level)
        kwargs.setdefault('port', DEFAULT_PORT)
        super(KingbaseMySQLDatabaseBase, self).init(database, **kwargs)
        for key in MYSQL_ONLY_PARAMS:
            self.connect_params.pop(key, None)

    def _set_server_version(self, conn):
        self.kingbase_server_version = getattr(conn, 'server_version', None)
        self.server_version = self.mysql_compat_version

    def get_binary_type(self):
        return self._adapter.get_binary_type()

    def is_connection_usable(self):
        if self._state.closed:
            return False
        return self._adapter.is_connection_usable(self._state.conn)

    def _connect(self):
        raise NotImplementedError(
            'Kingbase MySQL connection is not implemented in the skeleton.')


class KingbasePostgresqlDatabaseBase(PostgresqlDatabase):
    """Kingbase common layer on Peewee's PostgreSQL database base."""

    # Both slots: PostgresqlDatabase.init() picks one, and a missing psycopg2
    # makes it pick psycopg3 even with prefer_psycopg3=False.
    psycopg2_adapter = psycopg3_adapter = KingbaseAdapter

    def init(self, database, **kwargs):
        kwargs.setdefault('port', DEFAULT_PORT)
        super(KingbasePostgresqlDatabaseBase, self).init(database, **kwargs)

    def _set_server_version(self, conn):
        self.kingbase_server_version = getattr(conn, 'server_version', None)
        super(KingbasePostgresqlDatabaseBase, self)._set_server_version(conn)

    def _connect(self):
        raise NotImplementedError(
            'Kingbase PostgreSQL-wire connection is not implemented in the '
            'skeleton.')


def load_sync_driver(module='ksycopg2'):
    """Load the synchronous driver only when a connection is requested."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ImproperlyConfigured(
            '%s is required for synchronous Kingbase connections.' % module) from exc


def load_sync_extras(module='ksycopg2'):
    """Load the driver's ``extras`` module, which owns ``Json``."""
    try:
        return importlib.import_module(module + '.extras')
    except ImportError as exc:
        raise ImproperlyConfigured(
            '%s.extras is required for synchronous Kingbase connections.'
            % module) from exc


def load_async_driver(module='asynckb'):
    """Load the asynchronous driver only when a pool is requested."""
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ImproperlyConfigured(
            '%s is required for asynchronous Kingbase connections.' % module) from exc


def discover_database_mode(conn):
    """Discover the server mode before business SQL is executed."""
    try:
        cursor = conn.cursor()
        try:
            cursor.execute('SHOW database_mode')
            row = cursor.fetchone()
        finally:
            cursor.close()
        if not row or row[0] is None:
            raise ValueError('Kingbase database_mode returned no value.')
        return normalize_mode(row[0])
    except Exception as exc:
        try:
            conn.close()
        except Exception:
            pass
        if isinstance(exc, ValueError):
            raise ImproperlyConfigured(str(exc)) from exc
        raise ImproperlyConfigured(
            'Unable to discover Kingbase database_mode.') from exc


async def adiscover_database_mode(conn):
    """Async counterpart of :func:`discover_database_mode`."""
    try:
        row = await conn.fetchrow('SHOW database_mode')
        value = row[0] if row else None
        if value is None:
            raise ValueError('Kingbase database_mode returned no value.')
        return normalize_mode(value)
    except Exception as exc:
        try:
            await conn.close()
        except Exception:
            pass
        if isinstance(exc, ValueError):
            raise ImproperlyConfigured(str(exc)) from exc
        raise ImproperlyConfigured(
            'Unable to discover Kingbase database_mode.') from exc
