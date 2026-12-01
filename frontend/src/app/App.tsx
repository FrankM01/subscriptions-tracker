import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Shell } from "./Shell";
import { Dashboard } from "./Dashboard";
import { Subscriptions, SubscriptionDetail } from "../features/subscriptions";
import { Utilities, UtilityDetail } from "../features/utilities";
import { Debts, DebtDetail } from "../features/debts";
import { Expenses, ExpenseCategories } from "../features/expenses";

import { Incomes, IncomeCategories } from "../features/income";

function NotFound() {
  return <div className="not-found"><div className="eyebrow">PÁGINA NO ENCONTRADA</div><h1>Este camino no existe</h1><p>Vuelve al resumen y seguimos desde ahí.</p><a className="button button-primary" href="/">Ir al resumen</a></div>;
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Dashboard />} />
          <Route path="suscripciones" element={<Subscriptions />} />
          <Route path="suscripciones/:subscriptionId" element={<SubscriptionDetail />} />
          <Route path="servicios" element={<Utilities />} />
          <Route path="servicios/:utilityId" element={<UtilityDetail />} />
          <Route path="deudas" element={<Debts />} />
          <Route path="deudas/:debtId" element={<DebtDetail />} />
          <Route path="gastos" element={<Expenses />} />
          <Route path="gastos/categorias" element={<ExpenseCategories />} />
          <Route path="ingresos" element={<Incomes />} />
          <Route path="ingresos/categorias" element={<IncomeCategories />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
