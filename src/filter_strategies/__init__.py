from .top_n_and import TopNAndStrategy

_STRATEGIES = {
    "top-n-and": TopNAndStrategy,
}


def get_strategy(name: str, top_n: int = 2):
    """
    Return a ModFilterStrategy instance for the given name, or None for 'none'.

    Supported strategies:
      'top-n-and'  — top N mods enabled, rest disabled, in a single AND group
      'none'       — no stat filters (base type only)

    To add a new strategy: add the class to _STRATEGIES and a new choice to
    main.py's --filter-strategy argparse argument.
    """
    cls = _STRATEGIES.get(name)
    if cls is None:
        return None
    return cls(top_n=top_n)
