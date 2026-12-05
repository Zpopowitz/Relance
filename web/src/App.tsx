import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { DataGate } from "./context/DataContext";
import { ReviewProvider } from "./context/ReviewContext";
import { PortfolioPage } from "./pages/PortfolioPage";
import { ProjectPage } from "./pages/ProjectPage";

export function App() {
  return (
    <DataGate>
      {(catalog) => (
        <ReviewProvider key={`${catalog.source}:${catalog.generatedAt}`} catalog={catalog}>
          <Router />
        </ReviewProvider>
      )}
    </DataGate>
  );
}

function Router() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<PortfolioPage />} />
          <Route path="projects/:projectId" element={<ProjectPage />} />
          <Route
            path="*"
            element={
              <div>
                <h1>Page not found</h1>
                <p>That address is not part of Relance.</p>
              </div>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
