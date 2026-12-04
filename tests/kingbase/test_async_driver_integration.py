"""Verify the asynckb boundary without opening a database connection."""

import types
import unittest
from unittest.mock import AsyncMock
from unittest.mock import patch

from peewee import ImproperlyConfigured
from playhouse import kingbase_async


class TestAsynckbIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_three_modes_are_forwarded_to_driver_pool(self):
        async def connect(*, kes_mode=None):
            return None

        for cls, mode in (
                (kingbase_async.AsyncKingbaseMySQLDatabase, 'mysql'),
                (kingbase_async.AsyncKingbaseOracleDatabase, 'oracle'),
                (kingbase_async.AsyncKingbaseSQLServerDatabase, 'sqlserver')):
            with self.subTest(mode=mode):
                driver = types.SimpleNamespace(
                    connect=connect, create_pool=AsyncMock(return_value=object()))
                with patch.object(kingbase_async, 'asynckb', driver):
                    db = cls('unused')
                    await db.acreate_pool()
                self.assertEqual(
                    driver.create_pool.await_args.kwargs['kes_mode'], mode)

    async def test_driver_without_kes_mode_is_rejected_before_connecting(self):
        async def connect(*, host=None):
            return None

        driver = types.SimpleNamespace(
            connect=connect, create_pool=AsyncMock())
        with patch.object(kingbase_async, 'asynckb', driver):
            db = kingbase_async.AsyncKingbaseMySQLDatabase('unused')
            with self.assertRaisesRegex(ImproperlyConfigured, 'asynckb'):
                await db.acreate_pool()
        driver.create_pool.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
