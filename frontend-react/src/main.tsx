import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./library/Workspace";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
