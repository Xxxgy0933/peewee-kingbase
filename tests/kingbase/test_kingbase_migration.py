"""Kingbase migration paths skipped by Peewee's backend-specific tests."""

from peewee import Check
from peewee import DatabaseProxy
from peewee import FloatField
from peewee import IntegrityError
from peewee import Model
from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.migrate import migrate
from playhouse.migrate import SchemaMigrator
from playhouse.postgres_ext import BinaryJSONField

from tests.kingbase.test_sync_base import SyncKingbaseTestCase
from tests.kingbase._common import kingbase_mysql_connect_kwargs


class MigrationItem(Model):
    price = FloatField(default=0)

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class KingbaseMigrationTests:
    models = (MigrationItem,)

    def test_added_column_default_and_check(self):
        table = MigrationItem._meta.table_name
        original = MigrationItem.create(price=0.5)
        migrator = SchemaMigrator.from_database(self.db)
        field = FloatField(default=0.0, constraints=[Check('val < 1.0')])
        migrate(migrator.add_column(table, 'val', field))

        class MigratedItem(Model):
            price = FloatField()
            val = FloatField()

            class Meta:
                database = self.db
                schema = ('dbo' if self.database_mode == 'sqlserver'
                          else 'public')
                table_name = table

        self.assertEqual(MigratedItem.get_by_id(original.id).val, 0.0)
        with self.assertRaises(IntegrityError):
            MigratedItem.create(price=2.0, val=2.0)

    def test_check_constraint_can_be_added_and_removed(self):
        table = MigrationItem._meta.table_name
        migrator = SchemaMigrator.from_database(self.db)
        migrate(migrator.add_constraint(
            table, 'price_nonnegative', Check('price >= 0')))
        with self.assertRaises(IntegrityError):
            MigrationItem.create(price=-1)

        migrate(migrator.drop_constraint(table, 'price_nonnegative'))
        self.assertEqual(MigrationItem.create(price=-1).price, -1)

    def test_jsonb_column_with_gin_index(self):
        table = MigrationItem._meta.table_name
        migrator = SchemaMigrator.from_database(self.db)
        field = BinaryJSONField(null=True, index=True)
        migrate(migrator.add_column(table, 'metadata', field))

        columns = {column.name: column for column in self.db.get_columns(table)}
        self.assertEqual(columns['metadata'].data_type.lower(), 'jsonb')
        self.assertTrue(any(index.name == table + '_metadata'
                            for index in self.db.get_indexes(table)))


class TestKingbaseMySQLMigration(KingbaseMigrationTests, SyncKingbaseTestCase):
    database_mode = 'mysql'

    def test_explicit_strict_mode_rejects_null(self):
        settings = kingbase_mysql_connect_kwargs()
        db = KingbaseMySQLDatabase(sql_mode='STRICT_ALL_TABLES', **settings)
        try:
            db.connect()
            self.assertEqual(db.execute_sql('SHOW sql_mode').fetchone()[0],
                             'STRICT_ALL_TABLES')
            table = MigrationItem._meta.table_name
            with self.assertRaises(IntegrityError):
                db.execute_sql('INSERT INTO `%s` (`price`) VALUES (NULL)' %
                               table)
        finally:
            if not db.is_closed():
                db.close()


class TestKingbaseOracleMigration(KingbaseMigrationTests, SyncKingbaseTestCase):
    database_mode = 'oracle'


class TestKingbaseSQLServerMigration(KingbaseMigrationTests, SyncKingbaseTestCase):
    database_mode = 'sqlserver'
