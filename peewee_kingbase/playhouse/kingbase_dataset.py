"""Kingbase DataSet hierarchy aligned with ``playhouse.dataset``."""

from peewee import Database, Model
from playhouse.dataset import DataSet

from .kingbase_reflection import KingbaseIntrospector
from .kingbase_migrate import migrator_for


class KingbaseDataSetBase(DataSet):
    """Common synchronous Kingbase DataSet layer."""

    def __init__(self, url, include_views=False, **kwargs):
        # DataSet hard-codes native factories in its initializer, so initialize
        # the same state here without modifying Peewee's module globals.
        if not isinstance(url, Database):
            raise NotImplementedError(
                'Kingbase URL connections are not implemented in the skeleton.')
        self._database = url
        self._database_path = url.database
        self._database.connect(reuse_if_open=True)
        self._introspector = KingbaseIntrospector.from_database(self._database)
        self._include_views = include_views
        self._models = self._introspector.generate_models(
            skip_invalid=True,
            literal_column_names=True,
            include_views=include_views,
            **kwargs)
        self._migrator = migrator_for(self._database)

        class BaseModel(Model):
            class Meta:
                database = self._database
        self._base_model = BaseModel
        self._export_formats = self.get_export_formats()
        self._import_formats = self.get_import_formats()


class KingbaseDataSet(KingbaseDataSetBase):
    """Kingbase DataSet public entrypoint."""

    pass


__all__ = ['KingbaseDataSetBase', 'KingbaseDataSet']
