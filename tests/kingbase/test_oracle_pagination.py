"""Oracle pagination SQL compilation without a database connection."""

import unittest

from peewee import IntegerField
from peewee import Model
from playhouse.kingbase_native import KingbaseMySQLDatabase
from playhouse.kingbase_native import KingbaseOracleDatabase


oracle = KingbaseOracleDatabase('compile_only')
mysql = KingbaseMySQLDatabase('compile_only')


class OracleRow(Model):
    value = IntegerField()

    class Meta:
        database = oracle


class MySQLRow(Model):
    value = IntegerField()

    class Meta:
        database = mysql


class TestOraclePaginationSQL(unittest.TestCase):
    def test_limit_offset_and_parameter_order(self):
        sql, params = (OracleRow.select()
                       .where(OracleRow.value > 4)
                       .order_by(OracleRow.value)
                       .limit(2).offset(3).sql())
        self.assertTrue(sql.endswith(
            'ORDER BY "t1"."value" OFFSET %s ROWS FETCH NEXT %s ROWS ONLY'))
        self.assertEqual(params, [4, 3, 2])
        self.assertNotIn(' LIMIT ', sql)

    def test_limit_only_and_offset_only(self):
        sql, params = OracleRow.select().limit(2).sql()
        self.assertTrue(sql.endswith('OFFSET %s ROWS FETCH NEXT %s ROWS ONLY'))
        self.assertEqual(params, [0, 2])

        sql, params = OracleRow.select().offset(3).sql()
        self.assertTrue(sql.endswith('OFFSET %s ROWS'))
        self.assertEqual(params, [3])

    def test_nested_and_compound_selects(self):
        inner = OracleRow.select(OracleRow.value).limit(2).offset(1)
        sql, params = (OracleRow.select()
                       .where(OracleRow.value.in_(inner))
                       .limit(1).sql())
        self.assertIn('FETCH NEXT %s ROWS ONLY)) OFFSET %s ROWS', sql)
        self.assertEqual(params, [1, 2, 0, 1])

        compound = (OracleRow.select(OracleRow.value) |
                    OracleRow.select(OracleRow.value)).limit(2).offset(1)
        sql, params = compound.sql()
        self.assertTrue(sql.endswith('OFFSET %s ROWS FETCH NEXT %s ROWS ONLY'))
        self.assertEqual(params, [1, 2])

    def test_mysql_keeps_its_original_limit_syntax(self):
        sql, params = MySQLRow.select().limit(2).offset(3).sql()
        self.assertTrue(sql.endswith('LIMIT %s OFFSET %s'))
        self.assertEqual(params, [2, 3])


if __name__ == '__main__':
    unittest.main()
