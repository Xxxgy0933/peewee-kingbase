"""Independent, read-only connection checks for the three KingbaseES modes."""

import unittest
import uuid
import os
from unittest.mock import patch

from peewee import DatabaseError
from peewee import OperationalError

from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseSQLServerDatabase
from tests.kingbase._common import get_database_mode
from tests.kingbase._common import kingbase_mysql_connect_kwargs
from tests.kingbase._common import kingbase_oracle_connect_kwargs
from tests.kingbase._common import kingbase_sqlserver_connect_kwargs
from tests.kingbase import test_sync_base


class TestSyncConnectionModes(unittest.TestCase):

    def _check_connection(self, database_class, connect_kwargs, mode, sql):
        db = database_class(**connect_kwargs)
        self.assertTrue(db.is_closed())
        try:
            db.connect()
            self.assertFalse(db.is_closed())
            self.assertEqual(get_database_mode(db), mode)
            self.assertEqual(db.execute_sql(sql).fetchone()[0], 1)
        finally:
            if not db.is_closed():
                db.close()
        self.assertTrue(db.is_closed())

    def test_mysql_connect_and_mode(self):
        self._check_connection(
            KingbaseMySQLDatabase, kingbase_mysql_connect_kwargs(),
            'mysql', 'SELECT 1')

    def test_oracle_connect_and_mode(self):
        self._check_connection(
            KingbaseOracleDatabase, kingbase_oracle_connect_kwargs(),
            'oracle', 'SELECT 1 FROM DUAL')

    def test_sqlserver_connect_and_mode(self):
        self._check_connection(
            KingbaseSQLServerDatabase, kingbase_sqlserver_connect_kwargs(),
            'sqlserver', 'SELECT 1')

    def _check_invalid_connections(self, database_class, connect_kwargs,
                                   expected_mode):
        # A broken baseline must not make every negative case look successful.
        baseline = database_class(**connect_kwargs)
        try:
            baseline.connect()
            self.assertEqual(get_database_mode(baseline), expected_mode)
        finally:
            if not baseline.is_closed():
                baseline.close()

        scenarios = {
            'unknown_user': {'user': 'kb_missing_' + uuid.uuid4().hex[:12],
                             'password': 'invalid-password'},
            'unknown_database': {'database': 'kb_missing_' + uuid.uuid4().hex[:12]},
            'unreachable_port': {'port': 1},
        }
        for name, changes in scenarios.items():
            with self.subTest(scenario=name):
                kwargs = dict(connect_kwargs, **changes)
                db = database_class(**kwargs)
                try:
                    with self.assertRaises(OperationalError) as caught:
                        db.connect()
                    self.assertTrue(db.is_closed())
                    self.assertNotIn(kwargs['password'], str(caught.exception))
                finally:
                    if not db.is_closed():
                        db.close()

    def test_mysql_invalid_connections(self):
        self._check_invalid_connections(
            KingbaseMySQLDatabase, kingbase_mysql_connect_kwargs(), 'mysql')

    def test_oracle_invalid_connections(self):
        self._check_invalid_connections(
            KingbaseOracleDatabase, kingbase_oracle_connect_kwargs(), 'oracle')

    def test_sqlserver_invalid_connections(self):
        self._check_invalid_connections(
            KingbaseSQLServerDatabase, kingbase_sqlserver_connect_kwargs(),
            'sqlserver')

    def _check_wrong_mode(self, expected, actual, actual_class,
                          actual_kwargs, port_env, database_env, kwargs_name):
        # Connect to a real instance of another mode, then verify the fixture
        # rejects it before any model or business query is executed.
        kwargs = dict(actual_kwargs(), port=os.environ[port_env],
                      database=os.environ[database_env])
        if actual == 'sqlserver':
            kwargs['host'] = os.environ.get('KINGBASE_SQLSERVER_HOST',
                                            kwargs['host'])
            kwargs['user'] = os.environ.get('KINGBASE_SQLSERVER_USER',
                                            kwargs['user'])
            kwargs['password'] = os.environ.get(
                'KINGBASE_SQLSERVER_PASSWORD', kwargs['password'])
        baseline = actual_class(**kwargs)
        try:
            baseline.connect()
            self.assertEqual(get_database_mode(baseline), actual)
        finally:
            if not baseline.is_closed():
                baseline.close()
        case = type('WrongModeCase', (test_sync_base.SyncKingbaseTestCase,),
                    {'database_mode': expected, 'models': ()})
        with patch.object(test_sync_base, kwargs_name, return_value=kwargs):
            # Some dialects fail during session initialization, before the
            # fixture can run SHOW database_mode. Either path must reject it.
            with self.assertRaises((RuntimeError, DatabaseError)):
                case.setUpClass()
        self.assertTrue(case.db.is_closed())

    def test_mysql_rejects_oracle_instance(self):
        self._check_wrong_mode(
            'mysql', 'oracle', KingbaseOracleDatabase,
            kingbase_oracle_connect_kwargs, 'KINGBASE_ORACLE_PORT',
            'KINGBASE_ORACLE_ADMIN_DB', 'kingbase_mysql_connect_kwargs')

    def test_oracle_rejects_sqlserver_instance(self):
        self._check_wrong_mode(
            'oracle', 'sqlserver', KingbaseSQLServerDatabase,
            kingbase_sqlserver_connect_kwargs, 'KINGBASE_SQLSERVER_PORT',
            'KINGBASE_SQLSERVER_ADMIN_DB', 'kingbase_oracle_connect_kwargs')

    def test_sqlserver_rejects_mysql_instance(self):
        self._check_wrong_mode(
            'sqlserver', 'mysql', KingbaseMySQLDatabase,
            kingbase_mysql_connect_kwargs, 'KINGBASE_MYSQL_PORT',
            'KINGBASE_MYSQL_ADMIN_DB', 'kingbase_sqlserver_connect_kwargs')
