import pytest

from app.services.errors import ServiceError
from app.services.shares import ShareRow, rebalance, validation_error


def shares(rows):
    return [r.share for r in rows]


def test_three_offers_split_like_keitaro():
    rows = rebalance([ShareRow(1, 100), ShareRow(2, 0), ShareRow(3, 0)])
    assert shares(rows) == [33, 33, 34]
    assert validation_error(rows) is None


def test_four_offers_even():
    assert shares(rebalance([ShareRow(i, 0) for i in range(1, 5)])) == [25, 25, 25, 25]


def test_removed_offer_gets_zero_and_rest_is_rebalanced():
    rows = rebalance([ShareRow(1, 25), ShareRow(2, 25, removed=True), ShareRow(3, 25), ShareRow(4, 25)])
    assert shares(rows) == [33, 0, 33, 34]
    assert sum(r.share for r in rows if not r.removed) == 100


def test_pinned_share_is_kept_and_the_rest_split():
    # Сценарий из видео: закреплены 25%, остальные 75% на двоих — 37 и 38
    rows = rebalance([ShareRow(1, 25, pinned=True), ShareRow(2, 25), ShareRow(3, 25, removed=True), ShareRow(4, 0)])
    assert shares(rows) == [25, 37, 0, 38]


def test_remainder_goes_to_last_free_offers():
    rows = rebalance([ShareRow(1, 0), ShareRow(2, 10, pinned=True), ShareRow(3, 0), ShareRow(4, 0)])
    assert shares(rows) == [30, 10, 30, 30]
    rows = rebalance([ShareRow(i, 0) for i in range(1, 8)])  # 100 / 7 = 14, остаток 2
    assert shares(rows) == [14, 14, 14, 14, 14, 15, 15]


def test_all_pinned_must_sum_to_100():
    rows = rebalance([ShareRow(1, 60, pinned=True), ShareRow(2, 30, pinned=True)])
    assert shares(rows) == [60, 30]
    assert validation_error(rows) == "Сумма долей 90%, а должна быть 100%"


def test_pinned_over_100_is_rejected():
    with pytest.raises(ServiceError):
        rebalance([ShareRow(1, 70, pinned=True), ShareRow(2, 40, pinned=True), ShareRow(3, 0)])


def test_removed_pinned_offer_does_not_take_share():
    rows = rebalance([ShareRow(1, 80, pinned=True, removed=True), ShareRow(2, 0), ShareRow(3, 0)])
    assert shares(rows) == [0, 50, 50]


def test_cannot_remove_every_offer():
    rows = rebalance([ShareRow(1, 100, removed=True)])
    assert validation_error(rows) == "В потоке должен остаться хотя бы один оффер"


def test_duplicates_are_invalid():
    assert validation_error([ShareRow(1, 50), ShareRow(1, 50)]) is not None
