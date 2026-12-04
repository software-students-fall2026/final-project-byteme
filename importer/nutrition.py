"""Parse the nutrition values of a Food.com recipe."""

# Apart from calories, values are percentages of the daily value.
NUTRITION_KEYS = (
    "calories",
    "total_fat",
    "sugar",
    "sodium",
    "protein",
    "saturated_fat",
    "carbohydrates",
)


def parse_nutrition(values):
    """Return a nutrition dictionary, or {} if the values are invalid."""
    if len(values) != len(NUTRITION_KEYS):
        return {}
    try:
        return {key: float(value) for key, value in zip(NUTRITION_KEYS, values)}
    except (TypeError, ValueError):
        return {}
