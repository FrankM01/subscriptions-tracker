import { Link } from "react-router-dom";
import { Icon } from "../shared/ui/Icon";
import { UtilityDashboardSummary } from "../components/UtilityDashboardSummary";
import { ExpenseDashboardSummary } from "../components/ExpenseDashboardSummary";
import { DebtDashboardSummary } from "../features/debts";
import { useSubscriptionDashboard, SubscriptionDashboardSummary, SubscriptionDashboardAlerts } from "../features/subscriptions";

export function Dashboard() {
  const subscriptions = useSubscriptionDashboard();
  return <>
      <div className="page-heading dashboard-heading">
        <div><h1>Resumen</h1><p>Tus suscripciones, servicios, deudas y gastos diarios en un solo lugar.</p></div>
        <Link className="button button-primary" to="/suscripciones"><Icon name="plus" />Administrar suscripciones</Link>
      </div>
      <SubscriptionDashboardSummary state={subscriptions} />
      <UtilityDashboardSummary />
      <DebtDashboardSummary />
      <ExpenseDashboardSummary />
      <SubscriptionDashboardAlerts state={subscriptions} />
    </>;
}
