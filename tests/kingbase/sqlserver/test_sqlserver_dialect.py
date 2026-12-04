"""Focused synchronous SQL Server mode database and dialect regressions."""

from peewee import CharField
from peewee import DatabaseProxy
from peewee import Model
from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class SQLServerPerson(Model):
    name = CharField(unique=True)
    note = CharField()

    class Meta:
        database = DatabaseProxy()


class TestSQLServerDialect(SyncKingbaseTestCase):
    database_mode = 'sqlserver'
    models = (SQLServerPerson,)

    def test_crud_and_identity(self):
        row = SQLServerPerson.create(name='alpha', note='first')
        self.assertIsInstance(row.id, int)
        self.assertEqual(SQLServerPerson.get_by_id(row.id).note, 'first')
        SQLServerPerson.insert(id=row.id + 10, name='beta', note='second').execute()
        self.assertEqual(SQLServerPerson.get_by_id(row.id + 10).name, 'beta')

    def test_mode_and_reflection(self):
        self.assertEqual(self.db.execute_sql('SHOW database_mode').fetchone()[0],
                         'sqlserver')
        columns = {column.name: column for column in
                   self.db.get_columns(SQLServerPerson._meta.table_name)}
        self.assertTrue(columns['id'].identity)
        self.assertEqual(columns['name'].data_type, 'varchar')

    def test_case_insensitive_match_and_concat(self):
        SQLServerPerson.create(name='Alpha', note='first')
        row = (SQLServerPerson.select()
               .where(SQLServerPerson.name.ilike('alpha'))).get()
        self.assertEqual(row.name, 'Alpha')
        expression = SQLServerPerson.name + '-suffix'
        self.assertEqual(SQLServerPerson.select(expression).scalar(),
                         'Alpha-suffix')

    def test_offset_fetch_pagination_returns_expected_rows(self):
        for name in ('alice', 'bob', 'cindy', 'dave'):
            SQLServerPerson.create(name=name, note=name)

        query = (SQLServerPerson.select(SQLServerPerson.name)
                 .order_by(SQLServerPerson.name)
                 .limit(2).offset(1))
        sql, params = query.sql()
        self.assertIn('OFFSET %s ROWS FETCH NEXT %s ROWS ONLY', sql)
        self.assertEqual(params, [1, 2])
        self.assertEqual([row.name for row in query], ['bob', 'cindy'])
