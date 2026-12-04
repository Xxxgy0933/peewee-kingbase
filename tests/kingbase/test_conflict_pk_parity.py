"""Same conflict and explicit-primary-key scenarios in all three modes."""


from peewee import CharField
from peewee import DatabaseProxy
from peewee import ForeignKeyField
from peewee import Model

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class DualUniqueRow(Model):
    code = CharField(unique=True)
    email = CharField(unique=True)
    payload = CharField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class CatalogChild(Model):
    parent = ForeignKeyField(DualUniqueRow, backref='children')

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class ExplicitIdRow(Model):
    value = CharField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class ConflictAndPkParity:
    models = (DualUniqueRow, CatalogChild, ExplicitIdRow)

    def test_safe_recreate_preserves_data_and_unique_fk_catalog(self):
        parent = DualUniqueRow.create(
            code='kept', email='kept@example.test', payload='kept')
        CatalogChild.create(parent=parent)
        self.db.create_tables(self.models, safe=True)
        self.db.create_tables(self.models, safe=True)

        self.assertEqual(DualUniqueRow.get_by_id(parent.id).code, 'kept')
        self.assertEqual(CatalogChild.get().parent_id, parent.id)
        unique_indexes = [index for index in self.db.get_indexes(
            DualUniqueRow._meta.table_name, DualUniqueRow._meta.schema)
            if index.unique and index.columns == ['code']]
        self.assertEqual(len(unique_indexes), 1)
        foreign_keys = [fk for fk in self.db.get_foreign_keys(
            CatalogChild._meta.table_name, CatalogChild._meta.schema)
            if fk.column == 'parent_id' and
            fk.dest_table == DualUniqueRow._meta.table_name and
            fk.dest_column == 'id']
        self.assertEqual(len(foreign_keys), 1)

    def test_replace_conflicts_on_two_unique_keys(self):
        first = DualUniqueRow.create(
            code='c1', email='first@example.test', payload='first')
        second = DualUniqueRow.create(
            code='c2', email='second@example.test', payload='second')

        DualUniqueRow.replace(
            code='c1', email='second@example.test',
            payload='replacement').execute()

        rows = list(DualUniqueRow.select())
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].code, rows[0].email, rows[0].payload),
                         ('c1', 'second@example.test', 'replacement'))
        self.assertNotIn(rows[0].id, (first.id, second.id))

    def test_explicit_integer_primary_key(self):
        generated = ExplicitIdRow.create(value='generated')
        explicit_id = generated.id + 1000
        ExplicitIdRow.insert(id=explicit_id, value='explicit').execute()

        self.assertEqual(ExplicitIdRow.get_by_id(explicit_id).value,
                         'explicit')
        self.assertEqual(ExplicitIdRow.get_by_id(generated.id).value,
                         'generated')
        self.assertEqual(ExplicitIdRow.select().count(), 2)


class TestMySQLConflictAndPk(ConflictAndPkParity, SyncKingbaseTestCase):
    database_mode = 'mysql'

    def test_auto_primary_key_catalog_identity(self):
        columns = {column.name: column for column in self.db.get_columns(
            ExplicitIdRow._meta.table_name)}
        self.assertTrue(columns['id'].primary_key)
        self.assertTrue(columns['id'].identity)
        self.assertEqual(self.db.get_primary_keys(
            ExplicitIdRow._meta.table_name), ['id'])


class TestOracleConflictAndPk(ConflictAndPkParity, SyncKingbaseTestCase):
    database_mode = 'oracle'


class TestSQLServerConflictAndPk(ConflictAndPkParity, SyncKingbaseTestCase):
    database_mode = 'sqlserver'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._created_dbo = not bool(cls.db.execute_sql(
            "SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname = 'dbo'")
            .fetchone())
        if cls._created_dbo:
            cls.db.execute_sql('CREATE SCHEMA dbo')
        cls.db.execute_sql('SET search_path TO dbo, public')

    @classmethod
    def tearDownClass(cls):
        try:
            cls.db.execute_sql('SET search_path TO public')
            if cls._created_dbo:
                cls.db.execute_sql('DROP SCHEMA dbo')
        finally:
            super().tearDownClass()
