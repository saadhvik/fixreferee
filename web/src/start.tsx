import { StrictMode, type ComponentType } from "react";
import { hydrateRoot } from "react-dom/client";

// The page is already readable HTML. This only makes its buttons work.
export function start<P extends object>(Page: ComponentType<P>): void {
  const root = document.getElementById("root");
  if (!root?.dataset.props) return;
  // The build checked this data before writing it into the page.
  const props = JSON.parse(root.dataset.props) as P;
  hydrateRoot(
    root,
    <StrictMode>
      <Page {...props} />
    </StrictMode>,
  );
}
