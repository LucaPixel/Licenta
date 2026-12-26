import { z } from "zod";
import { MIN_ORDER_ID } from "./fields";

export const order = z.object({ id: z.number().int().min(MIN_ORDER_ID) });
