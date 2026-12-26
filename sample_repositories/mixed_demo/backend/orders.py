from limits import MIN_ORDER_ID


def valid_order(order_id: int) -> bool:
    return order_id >= MIN_ORDER_ID
