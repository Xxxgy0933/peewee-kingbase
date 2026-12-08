"""Plugin-local URL scheme registry skeleton.

The registry is intentionally separate from ``playhouse.db_url.schemes``.
Mode selection needs a live connection, so both entries stay explicit stubs.
"""


def _not_implemented(**params):
    raise NotImplementedError(
        'Kingbase URL connections are not implemented in the skeleton.')


schemes = {
    'kingbase': _not_implemented,
    'kingbase+pool': _not_implemented,
}


__all__ = ['schemes']
