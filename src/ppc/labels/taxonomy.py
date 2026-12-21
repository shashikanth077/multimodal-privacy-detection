"""The five-category taxonomy (D-096), without heavy imports.

Kept free of pandas so the API image (base dependencies only) can name the categories;
`ppc.labels.schema` re-exports everything here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    id: str
    column: str
    name: str  # target_category in data/label_mapping.csv


# Names must equal the mapped target categories in data/label_mapping.csv.
CATEGORIES: tuple[Category, ...] = (
    Category("C1", "C1_identity_personal_information", "Identity and Personal Information"),
    Category("C2", "C2_location", "Location"),
    Category("C3", "C3_health", "Health"),
    Category("C4", "C4_financial_information", "Financial Information"),
    Category("C5", "C5_minors", "Minors"),
)
BY_NAME = {c.name: c for c in CATEGORIES}
