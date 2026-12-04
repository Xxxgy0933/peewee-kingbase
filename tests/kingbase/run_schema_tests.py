"""Run reflection and migration regressions in disposable Kingbase databases.

The admin databases named by KINGBASE_*_ADMIN_DB are only used to create and
drop a randomly named test database. No existing application table is touched.
"""

import os
import subprocess
import sys
import uuid

from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.kingbase_native import KingbaseSQLServerDatabase


MODES = (
    ('mysql', KingbaseMySQLDatabase, 'KINGBASE_MYSQL_PORT',
     'KINGBASE_MYSQL_ADMIN_DB', 'KINGBASE_DB', 'kingbase_mysql',
     ('tests.kingbase.mysql.test_kingbase_reflection',
      'tests.kingbase.mysql.test_peewee_features',
      'tests.kingbase.mysql.test_sync_connection_resilience',
      'tests.kingbase.mysql.test_kingbase_mysql_dialect',
      'tests.kingbase.mysql.test_kingbase_mysql_upsert',
      'tests.kingbase.mysql.test_kingbase_mysql_datatypes',
      'tests.kingbase.test_kingbase_reflection_advanced.TestKingbaseMySQLAdvancedReflection',
      'tests.kingbase.test_kingbase_reflection_extended.TestKingbaseMySQLExtendedReflection',
      'tests.kingbase.test_kingbase_migration.TestKingbaseMySQLMigration',
      'tests.kingbase.test_kingbase_schema_lifecycle.TestKingbaseMySQLSchemaLifecycle')),
    ('oracle', KingbaseOracleDatabase, 'KINGBASE_ORACLE_PORT',
     'KINGBASE_ORACLE_ADMIN_DB', 'KINGBASE_ORACLE_DB', 'kingbase_oracle',
     ('tests.kingbase.test_kingbase_reflection_advanced.TestKingbaseOracleAdvancedReflection',
      'tests.kingbase.oracle.test_peewee_features',
      'tests.kingbase.oracle.test_oracle_smoke',
      'tests.kingbase.oracle.test_kingbase_oracle_dialect',
      'tests.kingbase.test_kingbase_reflection_extended.TestKingbaseOracleExtendedReflection',
      'tests.kingbase.test_kingbase_migration.TestKingbaseOracleMigration',
      'tests.kingbase.test_kingbase_schema_lifecycle.TestKingbaseOracleSchemaLifecycle',
      'tests.kingbase.test_sync_connections_other_modes.TestOracleSyncConnections')),
    ('sqlserver', KingbaseSQLServerDatabase, 'KINGBASE_SQLSERVER_PORT',
     'KINGBASE_SQLSERVER_ADMIN_DB', 'KINGBASE_SQLSERVER_DB',
     'kingbase_sqlserver',
     ('tests.kingbase.sqlserver.test_sqlserver_dialect',
      'tests.kingbase.test_kingbase_migration.TestKingbaseSQLServerMigration',
      'tests.kingbase.test_kingbase_schema_lifecycle.TestKingbaseSQLServerSchemaLifecycle',
      'tests.kingbase.test_sync_connections_other_modes.TestSQLServerSyncConnections')),
)


def _required(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError('Set %s before running Kingbase schema tests' % name)
    return value


def _mode(db):
    return str(db.execute_sql('SHOW database_mode').fetchone()[0]).lower()


def run_mode(spec):
    name, database_class, port_key, admin_key, db_key, engine, modules = spec
    host = _required('KINGBASE_HOST')
    port = int(_required(port_key))
    user = _required('KINGBASE_USER')
    password = _required('KINGBASE_PASSWORD')
    admin_name = _required(admin_key)
    test_name = 'kb_schema_%s_%s' % (name, uuid.uuid4().hex[:12])
    admin = database_class(admin_name, host=host, port=port,
                           user=user, password=password)
    created = False
    try:
        admin.connect()
        if _mode(admin) != name:
            raise RuntimeError('%s admin connection has wrong database_mode' % name)
        # The identifier is generated locally from a fixed prefix and hex UUID.
        delimiter = '`' if name == 'mysql' else '"'
        admin.execute_sql('CREATE DATABASE %s%s%s' % (
            delimiter, test_name, delimiter))
        created = True
        probe = database_class(test_name, host=host, port=port,
                               user=user, password=password)
        try:
            probe.connect()
            if _mode(probe) != name or probe.get_tables():
                raise RuntimeError('%s temporary database is not empty or has '
                                   'the wrong mode' % name)
        finally:
            if not probe.is_closed():
                probe.close()

        env = os.environ.copy()
        env['KINGBASE_PORT'] = str(port)
        env[db_key] = test_name
        env['PEEWEE_TEST_BACKEND'] = engine
        env['PEEWEE_TEST_VERBOSITY'] = '2'
        option_prefix = {'mysql': 'KINGBASE',
                         'oracle': 'KINGBASE_ORACLE',
                         'sqlserver': 'KINGBASE_SQLSERVER'}[name]
        for key, value in (('HOST', host), ('PORT', str(port)),
                           ('USER', user), ('PASSWORD', password)):
            env['PEEWEE_%s_%s' % (option_prefix, key)] = value
        command = [sys.executable, '-m', 'tests.kingbase.schema_suite',
                   'tests.reflection', 'tests.migrations', *modules]
        print('[SCHEMA] %s mode: isolated database %s' % (name, test_name),
              flush=True)
        result = subprocess.run(command, env=env, check=False)
        if result.returncode:
            raise RuntimeError('%s reflection/migration regression failed '
                               '(exit %d)' % (name, result.returncode))
    finally:
        if created:
            try:
                admin.execute_sql('DROP DATABASE %s%s%s' % (
                    delimiter, test_name, delimiter))
            finally:
                admin.close()
        elif not admin.is_closed():
            admin.close()


if __name__ == '__main__':
    for mode_spec in MODES:
        run_mode(mode_spec)
    print('[PASS] Kingbase reflection/migration (MySQL + Oracle)')
