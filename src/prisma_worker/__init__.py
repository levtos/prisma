"""Isolated Python worker: guard, warm base and one fresh child per calculation.

Standard library only and no import from core_contracts, so the whole package can be
replaced by the shared, versioned isolation package planned in Levtos/kaleido#33. The
application knows nothing but the socket protocol in ``guard``.
"""

INTERFACE = 1
