import { renderToString } from "react-dom/server";
import { App } from "./app";
export const html = renderToString(<App start="home" />);
