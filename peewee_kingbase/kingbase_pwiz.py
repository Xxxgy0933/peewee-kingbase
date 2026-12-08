"""Model-generation entrypoint for the independent Kingbase plugin."""

from .playhouse.kingbase_reflection import generate_models


def main(*args, **kwargs):
    """CLI entrypoint placeholder for the independent Kingbase package."""
    raise NotImplementedError(
        'Kingbase pwiz CLI is not implemented in the skeleton.')


__all__ = ['generate_models', 'main']
