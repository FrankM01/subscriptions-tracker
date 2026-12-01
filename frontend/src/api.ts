// Transitional API surface until A12.
import { debtApi } from "./features/debts";
import { subscriptionApi } from "./features/subscriptions";
import { utilityApi } from "./features/utilities";
import { expenseApi } from "./features/expenses";
export { ApiError } from "./shared/api";
export const api = { ...debtApi, ...subscriptionApi, ...utilityApi, ...expenseApi };
