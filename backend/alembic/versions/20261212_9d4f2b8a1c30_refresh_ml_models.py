"""refresh ML models to Microsoft Hospital Length of Stay benchmark

Removes legacy UCI Diabetes readmission_30d and length_of_stay v1.0.0 rows from ml_predictions
and model_versions so the registry syncs cleanly to prolonged_stay v1.0.0 and length_of_stay v2.0.0.

Revision ID: 9d4f2b8a1c30
Revises: 8c3e4a1b9d20
Create Date: 2026-12-12 01:00:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9d4f2b8a1c30"
down_revision: str | Sequence[str] | None = "8c3e4a1b9d20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Clean legacy model predictions and model versions superseded by the v2 clinical stay models."""
    op.execute(
        "DELETE FROM ml_predictions WHERE model_version_id IN ("
        "SELECT id FROM model_versions WHERE model_name = 'readmission_30d' "
        "OR (model_name = 'length_of_stay' AND version = '1.0.0'))"
    )
    op.execute(
        "DELETE FROM model_versions WHERE model_name = 'readmission_30d' "
        "OR (model_name = 'length_of_stay' AND version = '1.0.0')"
    )


def downgrade() -> None:
    """No-op: legacy model rows are repopulated by sync_registry if old artifacts are restored."""
