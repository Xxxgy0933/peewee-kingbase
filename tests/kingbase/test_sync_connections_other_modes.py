"""Pooled and reconnecting synchronous connections in non-MySQL modes."""

import threading
from concurrent.futures import ThreadPoolExecutor

from playhouse.kingbase_pool import PooledKingbaseOracleDatabase
from playhouse.kingbase_pool import PooledKingbaseSQLServerDatabase
from playhouse.kingbase_reconnect import ReconnectKingbaseOracleDatabase
from playhouse.kingbase_reconnect import ReconnectKingbaseSQLServerDatabase
from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class _ConnectionResilienceTests:
    pool_class = None
    reconnect_class = None

    def test_pool_reuses_connection_and_releases_workers(self):
        pool = self.pool_class(self.db.database, **self.db.connect_params,
                               max_connections=2)
        self.addCleanup(pool.close_all)
        pool.connect()
        first = pool.connection()
        self.assertEqual(pool.execute_sql('SHOW database_mode').fetchone()[0],
                         self.database_mode)
        pool.close()
        pool.connect()
        self.assertIs(pool.connection(), first)
        pool.close()

        barrier = threading.Barrier(2)

        def worker():
            with pool.connection_context():
                barrier.wait(timeout=5)
                return pool.execute_sql('SHOW database_mode').fetchone()[0]

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(worker) for _ in range(2)]
            self.assertEqual([future.result(timeout=10) for future in futures],
                             [self.database_mode] * 2)
        self.assertEqual(len(pool._in_use), 0)
        self.assertEqual(len(pool._connections), 2)

    def test_reconnect_after_closed_driver_connection(self):
        database = self.reconnect_class(self.db.database,
                                        **self.db.connect_params)
        self.addCleanup(lambda: database.close() if not database.is_closed()
                        else None)
        database.connect()
        old_connection = database.connection()
        old_connection.close()
        self.assertEqual(database.execute_sql('SHOW database_mode').fetchone()[0],
                         self.database_mode)
        self.assertIsNot(database.connection(), old_connection)


class TestOracleSyncConnections(_ConnectionResilienceTests,
                                SyncKingbaseTestCase):
    database_mode = 'oracle'
    pool_class = PooledKingbaseOracleDatabase
    reconnect_class = ReconnectKingbaseOracleDatabase


class TestSQLServerSyncConnections(_ConnectionResilienceTests,
                                   SyncKingbaseTestCase):
    database_mode = 'sqlserver'
    pool_class = PooledKingbaseSQLServerDatabase
    reconnect_class = ReconnectKingbaseSQLServerDatabase
