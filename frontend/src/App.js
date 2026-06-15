import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "sonner";
import { AppProvider } from "./context/AppContext";
import MainLayout from "./components/layout/MainLayout";

function App() {
  return (
    <AppProvider>
      <div className="App">
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<MainLayout />}>
              <Route index element={<MainLayout />} />
            </Route>
            <Route path="*" element={<MainLayout />} />
          </Routes>
        </BrowserRouter>
        <Toaster
          position="bottom-right"
          toastOptions={{
            classNames: {
              toast: "rounded-none border border-border bg-card text-card-foreground",
            },
          }}
        />
      </div>
    </AppProvider>
  );
}

export default App;
