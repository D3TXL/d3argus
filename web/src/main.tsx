import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { bootstrapToken } from "./api";
import { App, NoSession } from "./App";
import "./index.css";

const token = bootstrapToken();
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(<StrictMode>{token ? <App /> : <NoSession />}</StrictMode>);
}
