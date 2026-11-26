"""Доли офферов в потоке.

Правила (как в редакторе из видео к заданию):
- удалённый оффер получает 0% и остаётся в черновике, его можно вернуть;
- закреплённый оффер (pinned) сохраняет свою долю;
- всё, что осталось до 100%, делится поровну между незакреплёнными офферами;
- если поровну не делится, лишние проценты по одному достаются последним офферам в списке.
  Так делит сам Keitaro: три оффера — 33 / 33 / 34.
"""

from dataclasses import dataclass, replace

from app.services.errors import ServiceError

TOTAL = 100


@dataclass(frozen=True)
class ShareRow:
    offer_id: int
    share: int
    pinned: bool = False
    removed: bool = False


def rebalance(rows: list[ShareRow], total: int = TOTAL) -> list[ShareRow]:
    result = [replace(r, share=0) if r.removed else r for r in rows]
    active = [r for r in result if not r.removed]

    pinned_sum = sum(r.share for r in active if r.pinned)
    if pinned_sum > total:
        raise ServiceError(f"Закреплённые доли в сумме дают {pinned_sum}%, это больше {total}%. Открепите или уменьшите какую-то из них")

    free_ids = [r.offer_id for r in active if not r.pinned]
    if not free_ids:
        return result

    base, extra = divmod(total - pinned_sum, len(free_ids))
    # Последние `extra` свободных офферов получают +1%
    bonus = set(free_ids[len(free_ids) - extra :]) if extra else set()
    return [
        replace(r, share=base + (1 if r.offer_id in bonus else 0)) if not r.removed and not r.pinned else r
        for r in result
    ]


def validation_error(rows: list[ShareRow], total: int = TOTAL) -> str | None:
    """Почему этот набор нельзя отправлять в Keitaro (None — можно)."""
    active = [r for r in rows if not r.removed]
    if not active:
        return "В потоке должен остаться хотя бы один оффер"
    ids = [r.offer_id for r in rows]
    if len(ids) != len(set(ids)):
        return "Один и тот же оффер указан в потоке дважды"
    if any(not 0 <= r.share <= total for r in active):
        return f"Доля должна быть от 0 до {total}%"
    current = sum(r.share for r in active)
    if current != total:
        return f"Сумма долей {current}%, а должна быть {total}%"
    return None
