import { MonthlyBalance } from "../features/balance";
import { IncomeDashboardSummary } from "../features/income";
import { Link } from "react-router-dom";
import { Icon } from "../shared/ui/Icon";
import { UtilityDashboardSummary } from "../features/utilities";
import { ExpenseDashboardSummary } from "../features/expenses";
import { DebtDashboardSummary } from "../features/debts";
import { useSubscriptionDashboard, SubscriptionDashboardSummary, SubscriptionDashboardAlerts } from "../features/subscriptions";

export function Dashboard() {
  const subscriptions = useSubscriptionDashboard();
  return <>
      <div className="page-heading dashboard-heading">
        <div><h1>Resumen</h1><p>Tus ingresos, suscripciones, servicios, deudas y gastos diarios en un solo lugar.</p></div>
        <Link className="button button-primary" to="/suscripciones"><Icon name="plus" />Administrar suscripciones</Link>
      </div>
      <MonthlyBalance />
      <SubscriptionDashboardSummary state={subscriptions} />
      <UtilityDashboardSummary />
      <DebtDashboardSummary />
      <ExpenseDashboardSummary />
      <IncomeDashboardSummary />
      <SubscriptionDashboardAlerts state={subscriptions} />
    </>;
}
