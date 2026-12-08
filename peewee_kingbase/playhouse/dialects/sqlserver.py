"""SQL Server compatibility-mode skeleton."""

from ..kingbase_async import AsyncKingbasePostgresqlBase
from ..kingbase_base import (BaseKingbaseDialect,
                             KingbasePostgresqlDatabaseBase, register_dialect)
from ..kingbase_ext import KingbaseSQLServerJSONMethods


class KingbaseSQLServerDatabase(KingbasePostgresqlDatabaseBase):
    mode_name = 'sqlserver'
    json_methods = KingbaseSQLServerJSONMethods


class AsyncKingbaseSQLServerDatabase(AsyncKingbasePostgresqlBase):
    mode_name = 'sqlserver'
    json_methods = KingbaseSQLServerJSONMethods


@register_dialect
class SQLServerDialect(BaseKingbaseDialect):
    mode_name = 'sqlserver'
    database_class = KingbaseSQLServerDatabase
    async_database_class = AsyncKingbaseSQLServerDatabase


__all__ = [
    'AsyncKingbaseSQLServerDatabase',
    'KingbaseSQLServerDatabase',
    'SQLServerDialect']
