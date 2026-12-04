"""Kingbase MySQL mode synchronous conflict-write regression."""

from peewee import CharField, DatabaseProxy, IntegerField, Model

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


class HybridUpsertRow(Model):
    k = CharField(max_length=64, unique=True)
    v = IntegerField(default=0)

    class Meta:
        database = DatabaseProxy()
        schema = 'public'


class TestKingbaseMySQLUpsert(SyncKingbaseTestCase):
    database_mode = 'mysql'
    models = (HybridUpsertRow,)

    def test_update_and_ignore_conflict(self):
        HybridUpsertRow.create(k='dup-key', v=1)

        update = (HybridUpsertRow.insert(k='dup-key', v=99)
                  .on_conflict(update={HybridUpsertRow.v: 99}))
        self.assertIn('ON DUPLICATE KEY UPDATE', update.sql()[0].upper())
        update.execute()
        self.assertEqual(HybridUpsertRow.get(HybridUpsertRow.k == 'dup-key').v,
                         99)

        ignore = (HybridUpsertRow.insert(k='dup-key', v=88)
                  .on_conflict(action='IGNORE'))
        self.assertIn('INSERT IGNORE', ignore.sql()[0].upper())
        ignore.execute()
        self.assertEqual(HybridUpsertRow.get(HybridUpsertRow.k == 'dup-key').v,
                         99)

        preserve = (HybridUpsertRow.insert(k='dup-key', v=77)
                    .on_conflict(preserve=[HybridUpsertRow.k]))
        self.assertIn('ON DUPLICATE KEY UPDATE', preserve.sql()[0].upper())
        preserve.execute()
        self.assertEqual(HybridUpsertRow.get(HybridUpsertRow.k == 'dup-key').v,
                         99)
