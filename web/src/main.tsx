import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { bootstrapToken } from "./api";
import { App, NoSession } from "./App";
import { bootstrapShell } from "./desktop";
import "./index.css";

bootstrapShell();
const token = bootstrapToken();
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(<StrictMode>{token ? <App /> : <NoSession />}</StrictMode>);
}
