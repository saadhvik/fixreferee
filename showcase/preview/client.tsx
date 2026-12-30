import { createRoot, hydrateRoot } from "react-dom/client";
import { App } from "./app";
const root = document.getElementById("root")!;
if (window.location.hash.startsWith("#lab")) { root.textContent = ""; createRoot(root).render(<App start="lab" />); }
else hydrateRoot(root, <App start="home" />);
