import { Shell } from "./components/Shell";
import { LogsPage } from "./pages/LogsPage";
import { PeoplePage } from "./pages/PeoplePage";
import { PolicyPage } from "./pages/PolicyPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TestPage } from "./pages/TestPage";
import { ToolsPage } from "./pages/ToolsPage";
import { useApp } from "./state/app";

export function App() {
  const { page } = useApp();
  return (
    <Shell>
      {page === "test" && <TestPage />}
      {page === "tools" && <ToolsPage />}
      {page === "policy" && <PolicyPage />}
      {page === "people" && <PeoplePage />}
      {page === "logs" && <LogsPage />}
      {page === "settings" && <SettingsPage />}
    </Shell>
  );
}
