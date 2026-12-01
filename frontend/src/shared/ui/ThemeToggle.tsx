import { setTheme, useTheme } from "../theme";
import { Icon } from "./Icon";

export function ThemeToggle() {
  const theme = useTheme();
  const label = theme === "dark" ? "Activar modo claro" : "Activar modo oscuro";
  return <button className="button button-quiet theme-toggle" type="button" aria-label={label} title={label} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
    <Icon name={theme === "dark" ? "sun" : "moon"} />
  </button>;
}
