"""Migration dispatch through Peewee's public factory, without a server."""

import unittest

from peewee import MySQLDatabase
from peewee import PostgresqlDatabase
from peewee import SqliteDatabase
from playhouse.kingbase_migrate import KingbaseMySQLMigrator
from playhouse.kingbase_migrate import KingbaseSchemaMigrator
from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase
from playhouse.migrate import MySQLMigrator
from playhouse.migrate import PostgresqlMigrator
from playhouse.migrate import SchemaMigrator
from playhouse.migrate import SqliteMigrator


class TestMigratorDispatch(unittest.TestCase):
    def test_existing_migration_entry_selects_kingbase_dialect(self):
        cases = (
            (KingbaseMySQLDatabase('unused'), KingbaseMySQLMigrator),
            (KingbaseOracleDatabase('unused'), PostgresqlMigrator),
        )
        for database, expected in cases:
            with self.subTest(database=type(database).__name__):
                self.assertIs(type(SchemaMigrator.from_database(database)),
                              expected)
                self.assertIs(type(KingbaseSchemaMigrator.from_database(
                    database)), expected)

    def test_standard_backends_keep_their_migrators(self):
        cases = (
            (MySQLDatabase('unused'), MySQLMigrator),
            (PostgresqlDatabase('unused'), PostgresqlMigrator),
            (SqliteDatabase(':memory:'), SqliteMigrator),
        )
        for database, expected in cases:
            with self.subTest(database=type(database).__name__):
                self.assertIs(type(SchemaMigrator.from_database(database)),
                              expected)


if __name__ == '__main__':
    unittest.main()
