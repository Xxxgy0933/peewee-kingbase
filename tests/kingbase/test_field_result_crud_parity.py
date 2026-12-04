"""Comparable reflection, result, and synchronous ORM scenarios for all modes."""

from datetime import datetime
from decimal import Decimal

from peewee import BooleanField
from peewee import CharField
from peewee import DatabaseProxy
from peewee import DateTimeField
from peewee import DecimalField
from peewee import ForeignKeyField
from peewee import IntegrityError
from peewee import JOIN
from peewee import Model
from peewee import fn
from playhouse.kingbase_reflection import KingbaseIntrospector

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class ParityRecord(Model):
    name = CharField(unique=True)
    active = BooleanField()
    amount = DecimalField(max_digits=10, decimal_places=2)
    created_at = DateTimeField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class ParityDetail(Model):
    record = ForeignKeyField(ParityRecord, backref='details')
    label = CharField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class FieldResultCrudParity:
    models = (ParityRecord, ParityDetail)
    datetime_precision = 6

    def _create_record(self, name='alpha'):
        return ParityRecord.create(
            name=name, active=True, amount=Decimal('199.99'),
            created_at=datetime(2026, 5, 10, 15, 30, 0))

    def test_reflection_and_old_row_readback(self):
        original = self._create_record()
        table = ParityRecord._meta.table_name
        self.assertEqual(self.db.get_primary_keys(
            table, ParityRecord._meta.schema), ['id'])
        reflected = KingbaseIntrospector.from_database(
            self.db, schema=ParityRecord._meta.schema).generate_models(
                table_names=[table])[table]
        self.assertIsInstance(reflected.name, CharField)
        self.assertIsInstance(reflected.active, BooleanField)
        self.assertIsInstance(reflected.amount, DecimalField)
        self.assertIsInstance(reflected.created_at, DateTimeField)
        restored = reflected.get_by_id(original.id)
        self.assertEqual(restored.name, 'alpha')
        self.assertIs(restored.active, True)
        self.assertEqual(restored.amount, Decimal('199.99'))
        self.assertEqual(restored.created_at,
                         datetime(2026, 5, 10, 15, 30, 0))

    def test_result_alias_and_field_roundtrip(self):
        original = self._create_record()
        row = (ParityRecord.select(
            ParityRecord.name.alias('MiXeD_Name'),
            ParityRecord.active.alias('Active_Flag'),
            ParityRecord.amount.alias('Amount_Value'),
            ParityRecord.created_at.alias('Created_At'))
            .where(ParityRecord.id == original.id).dicts().get())
        self.assertEqual(set(row), {
            'MiXeD_Name', 'Active_Flag', 'Amount_Value', 'Created_At'})
        self.assertEqual(row['MiXeD_Name'], 'alpha')
        self.assertIs(row['Active_Flag'], True)
        self.assertEqual(row['Amount_Value'], Decimal('199.99'))
        self.assertEqual(row['Created_At'],
                         datetime(2026, 5, 10, 15, 30, 0))

    def test_subsecond_datetime_precision(self):
        expected = datetime(2026, 5, 10, 15, 30, 0, 123456)
        original = ParityRecord.create(
            name='precision', active=False, amount=Decimal('0.01'),
            created_at=expected)
        restored = ParityRecord.get_by_id(original.id)
        self.assertIs(restored.active, False)
        self.assertEqual(restored.amount, Decimal('0.01'))
        # The default MySQL-mode DATETIME column has second precision;
        # Oracle TIMESTAMP and SQL Server DATETIME2 retain six digits.
        self.assertEqual(restored.created_at, expected.replace(
            microsecond=123456 if self.datetime_precision == 6 else 0))

    def test_sync_create_read_update_delete(self):
        original = self._create_record()
        self.assertEqual(ParityRecord.get_by_id(original.id).name, 'alpha')
        (ParityRecord.update(name='updated')
         .where(ParityRecord.id == original.id).execute())
        self.assertEqual(ParityRecord.get_by_id(original.id).name, 'updated')
        (ParityRecord.delete()
         .where(ParityRecord.id == original.id).execute())
        self.assertEqual(ParityRecord.select().count(), 0)

    def test_foreign_key_join_and_aggregation(self):
        alpha = self._create_record()
        beta = self._create_record('beta')
        ParityDetail.create(record=alpha, label='first')
        ParityDetail.create(record=alpha, label='second')
        ParityDetail.create(record=beta, label='third')
        joined = (ParityDetail.select(ParityDetail, ParityRecord)
                  .join(ParityRecord)
                  .where(ParityRecord.name == 'alpha')
                  .order_by(ParityDetail.label))
        self.assertEqual([(item.label, item.record.name) for item in joined],
                         [('first', 'alpha'), ('second', 'alpha')])
        grouped = (ParityRecord.select(
            ParityRecord.name, fn.COUNT(ParityDetail.id).alias('detail_count'))
            .join(ParityDetail, JOIN.LEFT_OUTER)
            .group_by(ParityRecord.id, ParityRecord.name)
            .order_by(ParityRecord.name))
        self.assertEqual([(item.name, item.detail_count) for item in grouped],
                         [('alpha', 2), ('beta', 1)])

    def test_atomic_commit_and_rollback(self):
        with self.db.atomic():
            self._create_record()
        self.assertEqual(ParityRecord.select().count(), 1)
        with self.assertRaises(IntegrityError):
            with self.db.atomic():
                self._create_record('beta')
                self._create_record('alpha')
        self.assertEqual([row.name for row in ParityRecord.select()], ['alpha'])


class TestMySQLFieldResultCrud(FieldResultCrudParity, SyncKingbaseTestCase):
    database_mode = 'mysql'
    datetime_precision = 0


class TestOracleFieldResultCrud(FieldResultCrudParity, SyncKingbaseTestCase):
    database_mode = 'oracle'


class TestSQLServerFieldResultCrud(FieldResultCrudParity, SyncKingbaseTestCase):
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
