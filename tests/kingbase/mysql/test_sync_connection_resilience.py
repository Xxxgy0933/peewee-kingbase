"""Kingbase MySQL-mode synchronous pool and reconnect regressions."""

import threading
from concurrent.futures import ThreadPoolExecutor

from playhouse.kingbase_pool import PooledKingbaseMySQLDatabase
from playhouse.kingbase_reconnect import ReconnectKingbaseMySQLDatabase
from tests.kingbase._common import kingbase_mysql_connect_kwargs
from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class TestKingbaseSyncConnections(SyncKingbaseTestCase):
    database_mode = 'mysql'

    def test_pool_reuses_connection_and_releases_workers(self):
        pool = PooledKingbaseMySQLDatabase(
            **kingbase_mysql_connect_kwargs(), max_connections=2)
        self.addCleanup(pool.close_all)

        pool.connect()
        first = pool.connection()
        self.assertEqual(pool.execute_sql('SELECT 1').fetchone()[0], 1)
        pool.close()
        pool.connect()
        self.assertIs(pool.connection(), first)
        pool.close()

        barrier = threading.Barrier(2)

        def worker():
            with pool.connection_context():
                barrier.wait(timeout=5)
                return pool.execute_sql('SELECT 1').fetchone()[0]

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(worker) for _ in range(2)]
            self.assertEqual([future.result(timeout=10) for future in futures],
                             [1, 1])
        self.assertEqual(len(pool._in_use), 0)
        self.assertEqual(len(pool._connections), 2)

    def test_reconnect_after_closed_driver_connection(self):
        database = ReconnectKingbaseMySQLDatabase(
            **kingbase_mysql_connect_kwargs())
        self.addCleanup(lambda: database.close() if not database.is_closed() else None)
        database.connect()
        old_connection = database.connection()
        old_connection.close()

        self.assertEqual(database.execute_sql('SELECT 1').fetchone()[0], 1)
        self.assertIsNot(database.connection(), old_connection)
