"""Kingbase MySQL mode synchronous type round trips."""

import datetime
from decimal import Decimal

from peewee import BooleanField, DatabaseProxy, DateTimeField, DecimalField, Model
from playhouse.mysql_ext import JSONField

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class DataTypeTester(Model):
    is_active = BooleanField()
    price = DecimalField(max_digits=10, decimal_places=2)
    created_at = DateTimeField()
    metadata = JSONField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestKingbaseMySQLDataTypes(SyncKingbaseTestCase):
    database_mode = 'mysql'
    models = (DataTypeTester,)

    def test_type_round_trip(self):
        expected_time = datetime.datetime(2026, 5, 10, 15, 30, 0)
        expected_json = {
            'role': 'admin',
            'tags': ['python', 'kingbase'],
            'retry_count': 3,
        }
        row = DataTypeTester.create(
            is_active=True,
            price=Decimal('199.99'),
            created_at=expected_time,
            metadata=expected_json)
        result = DataTypeTester.get_by_id(row.id)

        self.assertIs(result.is_active, True)
        self.assertEqual(result.price, Decimal('199.99'))
        self.assertEqual(result.created_at, expected_time)
        self.assertEqual(result.metadata, expected_json)
