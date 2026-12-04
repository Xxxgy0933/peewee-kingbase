"""Kingbase MySQL mode: synchronous Peewee feature regression."""

from peewee import BooleanField
from peewee import CharField
from peewee import DatabaseProxy
from peewee import ForeignKeyField
from peewee import IntegrityError
from peewee import JOIN
from peewee import Model
from peewee import TextField
from peewee import fn

from tests.kingbase.test_sync_base import SyncKingbaseTestCase


db_proxy = DatabaseProxy()


class BaseModel(Model):
    class Meta:
        database = db_proxy
        schema = 'public'


class User(BaseModel):
    username = CharField(unique=True)


class Tweet(BaseModel):
    user = ForeignKeyField(User, backref='tweets')
    content = TextField()
    is_published = BooleanField(default=True)


class TestPeeweeFeatures(SyncKingbaseTestCase):
    database_mode = 'mysql'
    models = (User, Tweet)

    def test_basic_crud(self):
        user = User.create(username='alice')
        self.assertEqual(User.select().count(), 1)

        user.username = 'alice_updated'
        user.save()
        self.assertEqual(User.get_by_id(user.id).username, 'alice_updated')

        user.delete_instance()
        self.assertEqual(User.select().count(), 0)

    def test_foreign_key_and_joins(self):
        bob = User.create(username='bob')
        Tweet.create(user=bob, content='Hello Kingbase!')
        Tweet.create(user=bob, content='Testing ORM.')

        query = (Tweet
                 .select(Tweet, User)
                 .join(User)
                 .where(User.username == 'bob'))

        self.assertEqual(query.count(), 2)
        self.assertEqual(query[0].user.username, 'bob')

    def test_aggregation(self):
        cindy = User.create(username='cindy')
        Tweet.create(user=cindy, content='1')
        Tweet.create(user=cindy, content='2')

        query = (User
                 .select(User.username, fn.COUNT(Tweet.id).alias('tweet_count'))
                 .join(Tweet, JOIN.LEFT_OUTER)
                 .group_by(User.username)
                 .where(User.username == 'cindy'))

        result = list(query)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].tweet_count, 2)

    def test_transactions(self):
        with self.assertRaises(IntegrityError):
            with self.db.atomic():
                User.create(username='dave')
                User.create(username='dave')

        self.assertEqual(
            User.select().where(User.username == 'dave').count(), 0)

    def test_safe_schema_repeat(self):
        self.db.create_tables(self.models, safe=True)
        user_indexes = self.db.get_indexes(User._meta.table_name)
        self.assertEqual(
            len([index for index in user_indexes
                 if index.unique and index.columns == ['username']]), 1)
        self.assertEqual(len(self.db.get_foreign_keys(Tweet._meta.table_name)), 1)
