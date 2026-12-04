"""Kingbase MySQL mode SQL generation and synchronous CRUD smoke test."""

from peewee import Cast, CharField, DatabaseProxy, IntegerField, Model

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class HybridUser(Model):
    name = CharField(max_length=64)
    age = IntegerField()

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestKingbaseMySQLDialect(SyncKingbaseTestCase):
    database_mode = 'mysql'
    models = (HybridUser,)

    def test_insert_sql_and_crud(self):
        sql, params = HybridUser.insert(name='Alice', age=30).sql()
        self.assertIn('INSERT', sql.upper())
        self.assertEqual(params, ['Alice', 30])

        row = HybridUser.create(name='Alice', age=30)
        self.assertEqual(HybridUser.get_by_id(row.id).name, 'Alice')

    def test_bare_char_cast_preserves_text(self):
        value = 'AlphaSuffix'
        HybridUser.create(name=value, age=30)
        query = HybridUser.select(Cast(HybridUser.name, 'CHAR'))
        sql, params = query.sql()
        self.assertIn('CAST(', sql.upper())
        self.assertIn(' AS CHAR(255)', sql.upper())
        self.assertEqual(params, [])
        self.assertEqual(query.scalar(), value)

    def test_limit_offset_pagination_returns_expected_rows(self):
        for name in ('alice', 'bob', 'cindy', 'dave'):
            HybridUser.create(name=name, age=30)

        query = (HybridUser.select(HybridUser.name)
                 .order_by(HybridUser.name)
                 .limit(2).offset(1))
        sql, params = query.sql()
        self.assertIn('LIMIT %s OFFSET %s', sql)
        self.assertEqual(params, [2, 1])
        self.assertEqual([row.name for row in query], ['bob', 'cindy'])
