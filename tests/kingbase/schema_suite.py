"""Run Peewee's schema assertions with Kingbase reflection adaptation."""

import sys
import unittest

from playhouse.kingbase_reflection import KingbaseIntrospector
from playhouse.kingbase_reflection import generate_models

# Importing tests initializes its database from PEEWEE_TEST_BACKEND, which the
# parent process sets before this module is loaded.
from tests import reflection


def main(module_names):
    # Reflection still uses a test-process adapter. Migration uses Peewee's
    # production SchemaMigrator.from_database() dispatch without replacement.
    reflection.Introspector = KingbaseIntrospector
    reflection.generate_models = generate_models
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(module_names)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
