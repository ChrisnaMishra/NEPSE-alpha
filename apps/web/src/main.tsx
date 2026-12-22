import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./index.css";

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch((error) => {
      console.warn("NEPSE Alpha offline support could not be enabled:", error);
    });
  });
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
