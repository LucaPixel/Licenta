import { order } from "./order";
import { formatOrder } from "./format";

export function showOrder(data: unknown): string {
    return formatOrder(order.parse(data).id);
}
