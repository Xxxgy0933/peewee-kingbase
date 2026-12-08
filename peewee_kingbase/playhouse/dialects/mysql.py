"""MySQL compatibility-mode skeleton."""

from ..kingbase_async import AsyncKingbaseMySQLBase
from ..kingbase_base import (BaseKingbaseDialect,
                             KingbaseMySQLDatabaseBase, register_dialect)
from ..kingbase_ext import KingbaseMySQLJSONMethods


class KingbaseMySQLDatabase(KingbaseMySQLDatabaseBase):
    mode_name = 'mysql'
    json_methods = KingbaseMySQLJSONMethods


class AsyncKingbaseMySQLDatabase(AsyncKingbaseMySQLBase):
    mode_name = 'mysql'
    json_methods = KingbaseMySQLJSONMethods


@register_dialect
class MySQLDialect(BaseKingbaseDialect):
    mode_name = 'mysql'
    database_class = KingbaseMySQLDatabase
    async_database_class = AsyncKingbaseMySQLDatabase


__all__ = [
    'AsyncKingbaseMySQLDatabase', 'KingbaseMySQLDatabase', 'MySQLDialect']
