import { Route, Routes } from "react-router";
import { ConsoleUI } from "./components/ConsoleUI";
import { OverviewPage } from "./pages/OverviewPage";

import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/RequireAuth";
import { AuthPage } from "./pages/AuthPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ScanPage } from "./pages/ScanPage";
import { ScansPage } from "./pages/ScansPage";

export function App() {
  return (
    <ConsoleUI>
      <Routes>
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<OverviewPage />} />
          <Route path="/scans" element={<ScansPage />} />
          <Route path="/scans/:scanId" element={<ScanPage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </ConsoleUI>
  );
}
