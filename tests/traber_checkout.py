"""Path to the integration from the tag pinned in Prisma CI."""

from pathlib import Path

TRABER_COMPONENT = Path(__file__).resolve().parents[1] / ".traber/custom_components/traber"
