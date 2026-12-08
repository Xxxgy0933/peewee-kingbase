"""Oracle compatibility-mode skeleton."""

from ..kingbase_async import AsyncKingbasePostgresqlBase
from ..kingbase_base import (BaseKingbaseDialect,
                             KingbasePostgresqlDatabaseBase, register_dialect)
from ..kingbase_ext import KingbaseOracleJSONMethods


class KingbaseOracleDatabase(KingbasePostgresqlDatabaseBase):
    mode_name = 'oracle'
    json_methods = KingbaseOracleJSONMethods


class AsyncKingbaseOracleDatabase(AsyncKingbasePostgresqlBase):
    mode_name = 'oracle'
    json_methods = KingbaseOracleJSONMethods


@register_dialect
class OracleDialect(BaseKingbaseDialect):
    mode_name = 'oracle'
    database_class = KingbaseOracleDatabase
    async_database_class = AsyncKingbaseOracleDatabase


__all__ = [
    'AsyncKingbaseOracleDatabase', 'KingbaseOracleDatabase', 'OracleDialect']
