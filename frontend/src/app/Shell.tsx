import { NavLink, Outlet } from "react-router-dom";
import { formatDate, todayInLima } from "../shared/lib/format";
import { ThemeToggle } from "../shared/ui/ThemeToggle";
import { Icon } from "../shared/ui/Icon";
import { getAuthenticatedUserLabel, logout } from "../shared/auth";

export function Shell() {
  const userLabel = getAuthenticatedUserLabel();
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink className="brand" to="/" aria-label="Control Budget, ir al panel">
          <span className="brand-mark"><span /></span>
          <span className="brand-copy"><strong>Control Budget</strong><small>Tu espacio personal</small></span>
        </NavLink>
        <div className="sidebar-label">GESTIÓN</div>
        <nav className="main-nav" aria-label="Navegación principal">
          <NavLink to="/" end className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="overview" /><span>Resumen</span>
          </NavLink>
          <NavLink to="/suscripciones" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="subscriptions" /><span>Suscripciones</span>
          </NavLink>
          <NavLink to="/servicios" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="utilities" /><span>Servicios</span>
          </NavLink>
          <NavLink to="/deudas" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="debts" /><span>Deudas</span>
          </NavLink>
          <NavLink to="/gastos" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="expenses" /><span>Gastos diarios</span>
          </NavLink>
          <NavLink to="/ingresos" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
            <Icon name="income" /><span>Ingresos</span>
          </NavLink>
        </nav>
        <div className="sidebar-bottom">
          <span className="local-dot" />
          <span><strong>Guardado en PostgreSQL</strong><small>Persistido en tu entorno local</small></span>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="mobile-brand"><span className="brand-mark"><span /></span><strong>Control Budget</strong></div>
          <div className="topbar-actions">
            <div className="topbar-date"><span className="date-indicator" />{formatDate(todayInLima())}</div>
            <ThemeToggle />
            {userLabel && <span className="account-name">{userLabel}</span>}
            <button className="button button-quiet logout-button" type="button" onClick={() => void logout()}>
              Cerrar sesión
            </button>
          </div>
        </header>
        <div className="page-content"><Outlet /></div>
      </main>
      <nav className="mobile-nav" aria-label="Navegación principal">
        <NavLink to="/" end className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="overview" /><span>Resumen</span>
        </NavLink>
        <NavLink to="/suscripciones" aria-label="Suscripciones" className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="subscriptions" /><span>Suscrip.</span>
        </NavLink>
        <NavLink to="/servicios" className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="utilities" /><span>Servicios</span>
        </NavLink>
        <NavLink to="/deudas" className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="debts" /><span>Deudas</span>
        </NavLink>
        <NavLink to="/gastos" aria-label="Gastos diarios" className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="expenses" /><span>Gastos</span>
        </NavLink>
        <NavLink to="/ingresos" className={({ isActive }) => `mobile-nav-link${isActive ? " active" : ""}`}>
          <Icon name="income" /><span>Ingresos</span>
        </NavLink>
      </nav>
    </div>
  );
}
