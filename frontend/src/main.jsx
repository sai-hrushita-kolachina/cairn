import "./styles.css";
import React from "react";
import { createRoot } from "react-dom/client";

import "@fontsource-variable/schibsted-grotesk";
import "@fontsource-variable/jetbrains-mono";

import App from "./App.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";



createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <AuthProvider>
      <App />
    </AuthProvider>
  </React.StrictMode>
);
