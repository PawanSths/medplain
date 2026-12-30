import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { Loading } from "./components/ui";
import "./index.css";
import { ApiError } from "./lib/api";
import { About, NotFound, Welcome } from "./pages/About";
import { Dashboard } from "./pages/Dashboard";
import { DictionaryPage, TermPage } from "./pages/Dictionary";
import { LibraryPage } from "./pages/Library";
import { ReportsPage, ReportProgressPage, ReportUploadPage } from "./pages/Reports";
import { AskPage } from "./pages/Ask";
import { ReportPage, ResultPage } from "./pages/Report";
import { SavedItemPage, SavedPage } from "./pages/Saved";
import { SettingsLayout, AiSettings, GeneralSettings, LanguageSettings, PrivacySettings } from "./pages/Settings";
import { TopicPage, TopicsPage } from "./pages/Topics";
import { VerifyPage } from "./pages/Verify";

// The chart library is large, so the two pages that use it load on demand.
const SimplifyPage = lazy(() => import("./pages/Simplify"));
const ReadabilityPage = lazy(() => import("./pages/Readability"));
const later = (el: React.ReactNode) => <Suspense fallback={<Loading />}>{el}</Suspense>;

const client = new QueryClient({
  defaultOptions: { queries: { retry: (n, e) => n < 1 && !(e instanceof ApiError && e.status >= 400), refetchOnWindowFocus: false } },
});

const router = createBrowserRouter([
  { path: "/welcome", element: <Welcome /> },
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Dashboard /> },
      { path: "/topics", element: <TopicsPage /> }, { path: "/topics/:id", element: <TopicPage /> },
      { path: "/dictionary", element: <DictionaryPage /> }, { path: "/dictionary/:id", element: <TermPage /> },
      { path: "/simplify", element: later(<SimplifyPage />) }, { path: "/readability", element: later(<ReadabilityPage />) },
      { path: "/reports", element: <ReportsPage /> }, { path: "/reports/new", element: <ReportUploadPage /> }, { path: "/reports/:id/progress", element: <ReportProgressPage /> },
      { path: "/reports/:id/verify", element: <VerifyPage /> }, { path: "/reports/:id", element: <ReportPage /> }, { path: "/reports/:id/results/:rid", element: <ResultPage /> }, { path: "/reports/:id/ask", element: <AskPage /> },
      { path: "/library", element: <LibraryPage /> }, { path: "/saved", element: <SavedPage /> }, { path: "/saved/:id", element: <SavedItemPage /> },
      { path: "/settings", element: <SettingsLayout />, children: [{ index: true, element: <GeneralSettings /> }, { path: "language", element: <LanguageSettings /> }, { path: "privacy", element: <PrivacySettings /> }, { path: "ai", element: <AiSettings /> }] },
      { path: "/about", element: <About /> }, { path: "*", element: <NotFound /> },
    ],
  },
]);

const root = document.getElementById("root");
if (root) createRoot(root).render(<StrictMode><ErrorBoundary><QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider></ErrorBoundary></StrictMode>);
