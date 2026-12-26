"""Choix de passages représentatifs, commun au résumé (T09) et à la classification (T10)."""


def representative_indices(total: int, limit: int) -> list[int]:
    """Au plus `limit` indices répartis sur tout le document, extrémités comprises, sans doublon."""
    if total <= limit:
        return list(range(total))
    return [i * (total - 1) // (limit - 1) for i in range(limit)]
