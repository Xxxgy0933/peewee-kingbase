"""Synchronous pools built on Peewee's ``PooledDatabase``."""

from playhouse.pool import PooledDatabase

from .kingbase_base import load_sync_driver
from ..kingbase_peewee import (KingbaseMySQLDatabase, KingbaseOracleDatabase,
                               KingbaseSQLServerDatabase)


class KingbasePoolBase(PooledDatabase):
    """Common Kingbase connection-state checks for synchronous pools."""

    def _is_closed(self, conn):
        if getattr(conn, 'closed', False):
            return True
        get_status = getattr(conn, 'get_transaction_status', None)
        if get_status is None:
            return False
        extensions = getattr(load_sync_driver(), 'extensions', None)
        if extensions is None:
            return False
        txn_status = get_status()
        if txn_status == extensions.TRANSACTION_STATUS_UNKNOWN:
            return True
        if txn_status != extensions.TRANSACTION_STATUS_IDLE:
            conn.rollback()
        return False

    def _can_reuse(self, conn):
        if getattr(conn, 'closed', False):
            return False
        get_status = getattr(conn, 'get_transaction_status', None)
        if get_status is None:
            return True
        extensions = getattr(load_sync_driver(), 'extensions', None)
        if extensions is None:
            return True
        txn_status = get_status()
        if txn_status == extensions.TRANSACTION_STATUS_UNKNOWN:
            return False
        if txn_status == extensions.TRANSACTION_STATUS_INERROR:
            conn.reset()
        elif txn_status != extensions.TRANSACTION_STATUS_IDLE:
            conn.rollback()
        return True


class PooledKingbaseMySQLDatabase(KingbasePoolBase,
                                  KingbaseMySQLDatabase):
    pass


class PooledKingbaseOracleDatabase(KingbasePoolBase,
                                   KingbaseOracleDatabase):
    pass


class PooledKingbaseSQLServerDatabase(KingbasePoolBase,
                                      KingbaseSQLServerDatabase):
    pass


__all__ = [
    'KingbasePoolBase', 'PooledKingbaseMySQLDatabase',
    'PooledKingbaseOracleDatabase', 'PooledKingbaseSQLServerDatabase']
